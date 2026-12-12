"""The config flow: Bluetooth discovery, the user step and the connection check."""

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bleak.exc import BleakError
from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ooni_connect.const import DOMAIN

from .conftest import ADDRESS, NAME, ble_device, service_info

FLOW = "custom_components.ooni_connect.config_flow"
OTHER = "11:22:33:44:55:66"


class FakeCheck:
    """The one-shot connection of the connection check."""

    def __init__(self) -> None:
        """A hub in range that accepts the connection."""
        self.in_range = True
        self.client = MagicMock(name="BleakClient")
        self.client.is_connected = True
        self.client.disconnect = AsyncMock()
        self.establish = AsyncMock(return_value=self.client)
        self.discovered = [service_info()]


@pytest.fixture
def check() -> Generator[FakeCheck]:
    """The Bluetooth stack as the config flow sees it."""
    fake = FakeCheck()
    with (
        patch(f"{FLOW}.establish_connection", new=fake.establish),
        patch(
            f"{FLOW}.async_ble_device_from_address",
            side_effect=lambda hass, address, connectable: (
                ble_device(address) if fake.in_range else None
            ),
        ),
        patch(
            f"{FLOW}.async_discovered_service_info",
            side_effect=lambda hass: fake.discovered,
        ),
        patch("custom_components.ooni_connect.async_setup_entry", return_value=True),
    ):
        yield fake


async def test_bluetooth_discovery(hass: HomeAssistant, check: FakeCheck) -> None:
    MockConfigEntry(
        domain=DOMAIN, data={CONF_ADDRESS: OTHER, CONF_NAME: NAME}, unique_id=OTHER
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "bluetooth_confirm"
    assert result["description_placeholders"] == {"name": NAME}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == NAME
    assert result["data"] == {CONF_ADDRESS: ADDRESS, CONF_NAME: NAME}
    assert result["result"].unique_id == ADDRESS
    assert check.establish.call_args.kwargs["max_attempts"] == 1
    check.client.disconnect.assert_awaited_once()


@pytest.mark.parametrize("name", ["Thermometer", None])
async def test_bluetooth_discovery_of_another_device(
    hass: HomeAssistant, check: FakeCheck, name: str | None
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info(name=name)
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_ooni_device"


async def test_bluetooth_discovery_of_a_configured_hub(
    hass: HomeAssistant, check: FakeCheck, config_entry: MockConfigEntry
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_bluetooth_discovery_completes_an_entry_without_unique_id(
    hass: HomeAssistant, check: FakeCheck
) -> None:
    legacy = MockConfigEntry(
        domain=DOMAIN, data={CONF_ADDRESS: ADDRESS, CONF_NAME: NAME}, unique_id=None
    )
    legacy.add_to_hass(hass)
    unrelated = MockConfigEntry(
        domain=DOMAIN, data={CONF_ADDRESS: OTHER, CONF_NAME: NAME}, unique_id=None
    )
    unrelated.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert legacy.unique_id == ADDRESS
    assert unrelated.unique_id is None


async def test_bluetooth_discovery_of_an_entry_with_another_unique_id(
    hass: HomeAssistant, check: FakeCheck
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_ADDRESS: ADDRESS, CONF_NAME: NAME}, unique_id="x"
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.unique_id == "x"


async def test_user_picks_a_hub(hass: HomeAssistant, check: FakeCheck) -> None:
    configured = MockConfigEntry(
        domain=DOMAIN, data={CONF_ADDRESS: OTHER, CONF_NAME: NAME}, unique_id=OTHER
    )
    configured.add_to_hass(hass)
    check.discovered = [
        service_info(address=OTHER),
        service_info(address="22:33:44:55:66:77", name="Speaker"),
        service_info(),
    ]

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    schema = result["data_schema"].schema[CONF_ADDRESS]
    assert schema.container == {ADDRESS: NAME}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: ADDRESS}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_ADDRESS: ADDRESS, CONF_NAME: NAME}
    assert result["result"].unique_id == ADDRESS


async def test_user_without_hubs_nearby(hass: HomeAssistant, check: FakeCheck) -> None:
    check.discovered = [service_info(name="Speaker")]

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (
            {"in_range": False},
            f"Device {ADDRESS} not found in Bluetooth scanner",
        ),
        ({"error": TimeoutError()}, "Connection timed out after 10 seconds"),
        (
            {
                "error": BleakError(
                    "Failed to connect: Interference/range; External Bluetooth adapter"
                )
            },
            "Failed to connect",
        ),
        ({"error": BleakError("Device busy")}, "Device busy"),
        (
            {"connected": False},
            "Connection established but device disconnected immediately",
        ),
    ],
)
async def test_the_hub_cannot_be_reached(
    hass: HomeAssistant, check: FakeCheck, failure: dict, message: str
) -> None:
    check.in_range = failure.get("in_range", True)
    check.establish.side_effect = failure.get("error")
    check.client.is_connected = failure.get("connected", True)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info(rssi=-91)
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "connection_check"
    assert result["description_placeholders"] == {
        "name": NAME,
        "rssi": "-91",
        "error": message,
    }

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_ADDRESS: ADDRESS, CONF_NAME: NAME}


async def test_unknown_signal_strength(hass: HomeAssistant, check: FakeCheck) -> None:
    check.in_range = False

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    check.discovered = []
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: ADDRESS}
    )

    assert result["step_id"] == "connection_check"
    assert result["description_placeholders"]["rssi"] == "unknown"


async def test_disconnect_errors_after_the_check_are_ignored(
    hass: HomeAssistant, check: FakeCheck
) -> None:
    check.client.disconnect.side_effect = BleakError("gone")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_no_check_when_already_connected(
    hass: HomeAssistant, check: FakeCheck
) -> None:
    hass.data[DOMAIN] = {
        "other": MagicMock(address=OTHER, is_connected=True),
        "this": MagicMock(address=ADDRESS, is_connected=True),
    }

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    check.establish.assert_not_awaited()


async def test_check_when_the_other_coordinator_is_not_connected(
    hass: HomeAssistant, check: FakeCheck
) -> None:
    hass.data[DOMAIN] = {"this": MagicMock(address=ADDRESS, is_connected=False)}

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    check.establish.assert_awaited_once()


@pytest.mark.parametrize(
    "advertisement",
    [
        {"manufacturer_data": {34714: b"\x00"}},
        {"service_uuids": ["0000CEE0-0000-1000-8000-00805F9B34FB"]},
    ],
    ids=["manufacturer id", "service uuid"],
)
async def test_bluetooth_discovery_of_a_hub_without_name(
    hass: HomeAssistant, check: FakeCheck, advertisement: dict
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_BLUETOOTH},
        data=service_info(name=None, **advertisement),
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "bluetooth_confirm"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == ADDRESS
    assert result["data"] == {CONF_ADDRESS: ADDRESS, CONF_NAME: ADDRESS}


async def test_user_lists_hubs_without_name(
    hass: HomeAssistant, check: FakeCheck
) -> None:
    check.discovered = [
        service_info(name=None, manufacturer_data={34714: b"\x00"}),
        service_info(address=OTHER, name="Speaker"),
    ]

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    assert result["data_schema"].schema[CONF_ADDRESS].container == {ADDRESS: ADDRESS}
