"""Fixtures: a fake Ooni Connect hub over a mocked Bluetooth stack."""

from __future__ import annotations

import asyncio
import inspect
import struct
import time
from collections.abc import Callable, Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from homeassistant.components.bluetooth import (
    BluetoothChange,
    BluetoothServiceInfoBleak,
)
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ooni_connect.const import DOMAIN

ADDRESS = "AA:BB:CC:DD:EE:FF"
NAME = "Ooni_DT_Hub"
#: The bit flags of the first byte of a notification.
CELSIUS = 0x10
PROBE_1 = 0x04
PROBE_2 = 0x08
ECO = 0x80
#: What the hub sends for a channel without a reading.
NO_READING = 65532


def packet(
    *,
    flags: int = CELSIUS | PROBE_1,
    ambient_a: int = 401,
    ambient_b: int = 389,
    probe_p1: int = 63,
    probe_p2: int = NO_READING,
    battery: int = 87,
) -> bytes:
    """A notification of the hub (11 bytes, temperatures little endian)."""
    return (
        bytes([flags, 0])
        + struct.pack("<4H", ambient_a, ambient_b, probe_p1, probe_p2)
        + bytes([battery])
    )


#: bleak < 1.0 (Home Assistant 2024.12) wants the RSSI of a device.
_DEVICE_HAS_RSSI = "rssi" in inspect.signature(BLEDevice.__init__).parameters


def ble_device(address: str = ADDRESS, name: str | None = NAME) -> BLEDevice:
    """A Bluetooth device."""
    if _DEVICE_HAS_RSSI:
        return BLEDevice(address, name, None, rssi=-60)
    return BLEDevice(address, name, None)


def service_info(
    address: str = ADDRESS,
    name: str | None = NAME,
    rssi: int = -60,
    manufacturer_data: dict[int, bytes] | None = None,
    service_uuids: list[str] | None = None,
) -> BluetoothServiceInfoBleak:
    """What Home Assistant's Bluetooth integration knows of an advertisement."""
    manufacturer_data = manufacturer_data or {0xFFFF: b"\x01\x02"}
    service_uuids = service_uuids or []
    advertisement = AdvertisementData(
        local_name=name,
        manufacturer_data=manufacturer_data,
        service_data={},
        service_uuids=service_uuids,
        tx_power=-127,
        rssi=rssi,
        platform_data=(),
    )
    return BluetoothServiceInfoBleak(
        name=name or address,
        address=address,
        rssi=rssi,
        manufacturer_data=manufacturer_data,
        service_data={},
        service_uuids=service_uuids,
        source="local",
        device=ble_device(address, name),
        advertisement=advertisement,
        connectable=True,
        time=time.monotonic(),
        tx_power=-127,
    )


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components/."""


@pytest.fixture(autouse=True)
def bluetooth(enable_bluetooth: None) -> None:
    """Home Assistant's Bluetooth integration, with a mocked scanner."""


@pytest.fixture(autouse=True)
def short_shutdown_timeout() -> Generator[None]:
    """An unload waits 0.2 s (not 10) for a connection attempt that hangs."""
    with patch("custom_components.ooni_connect.coordinator.SHUTDOWN_TIMEOUT", 0.2):
        yield


async def settle(hass: HomeAssistant) -> None:
    """Let everything run, the connection attempts (background tasks) too."""
    await hass.async_block_till_done(wait_background_tasks=True)


class FakeHub:
    """The hub as the BLE stack shows it: a fake BleakClient and callbacks."""

    def __init__(self) -> None:
        """A hub in range that accepts connections."""
        self.in_range = True
        self.client = self.new_client()
        self.establish = AsyncMock(side_effect=self._establish)
        #: Raised by the next connection attempts (None: they succeed).
        self.failure: Exception | None = None
        self.disconnected_callback: Callable[[Any], None] | None = None
        self.advertisement_callback: Callable[[Any, Any], None] | None = None
        self.unsubscribe = MagicMock(name="unsubscribe")

    @staticmethod
    def new_client() -> MagicMock:
        """A BleakClient (the next connections use it once it is ``client``)."""
        client = MagicMock(name="BleakClient")
        client.address = ADDRESS
        client.is_connected = True
        client.start_notify = AsyncMock()
        client.disconnect = AsyncMock()
        return client

    async def _establish(self, *args: Any, **kwargs: Any) -> MagicMock:
        if self.failure is not None:
            raise self.failure
        client = self.client
        callback = kwargs.get("disconnected_callback")
        self.disconnected_callback = callback

        async def disconnect() -> None:
            # bleak calls the disconnected callback of that connection.
            self._drop(client, callback)

        client.disconnect.side_effect = disconnect
        # A real connection takes a while: let the loop run meanwhile.
        await asyncio.sleep(0)
        client.is_connected = True
        return client

    def register(self, hass: Any, callback: Any, matcher: Any, mode: Any) -> Any:
        """``async_register_callback``: keep the callback of advertisements."""
        assert matcher["address"] == ADDRESS
        assert matcher["connectable"] is True
        self.advertisement_callback = callback
        return self.unsubscribe

    def advertise(self) -> None:
        """The hub advertises (it was turned on, or is back in range)."""
        assert self.advertisement_callback is not None
        self.advertisement_callback(service_info(), BluetoothChange.ADVERTISEMENT)

    def device(self, hass: Any, address: str, connectable: bool) -> Any:
        """``async_ble_device_from_address``."""
        return ble_device(address) if self.in_range else None

    @property
    def notify(self) -> Callable[[Any, bytearray], None]:
        """The notification handler the integration subscribed."""
        return self.client.start_notify.call_args.args[1]

    def send(self, data: bytes) -> None:
        """Notify a packet."""
        self.notify(MagicMock(), bytearray(data))

    def drop(self) -> None:
        """Lose the connection, as bleak reports it."""
        self._drop(self.client, self.disconnected_callback)

    @staticmethod
    def _drop(client: MagicMock, callback: Callable[[Any], None] | None) -> None:
        client.is_connected = False
        if callback is not None:
            callback(client)


@pytest.fixture
def hub() -> Generator[FakeHub]:
    """The fake hub, wired into the coordinator."""
    fake = FakeHub()
    with (
        patch(
            "custom_components.ooni_connect.coordinator.async_ble_device_from_address",
            side_effect=fake.device,
        ),
        patch(
            "custom_components.ooni_connect.ooni_connect_bluetooth.client."
            "establish_connection",
            new=fake.establish,
        ),
        patch(
            "custom_components.ooni_connect.coordinator.async_register_callback",
            side_effect=fake.register,
        ),
    ):
        yield fake


@pytest.fixture
def config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """The config entry of the hub."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id=ADDRESS,
        title=NAME,
        data={CONF_ADDRESS: ADDRESS, CONF_NAME: NAME},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def init_integration(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> MockConfigEntry:
    """The integration, set up and connected to the fake hub."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await settle(hass)
    return config_entry
