"""Diagnostics: the connection and the last packet."""

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ooni_connect.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import ADDRESS, CELSIUS, NAME, PROBE_1, FakeHub, packet, settle


async def test_connected_with_a_packet(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(flags=CELSIUS | PROBE_1, ambient_a=401, battery=87))
    await settle(hass)

    diagnostics = await async_get_config_entry_diagnostics(hass, init_integration)

    assert diagnostics == {
        "entry": {"title": NAME, "data": {"address": ADDRESS, "name": NAME}},
        "connection": {
            "connected": True,
            "connecting": False,
            "seconds_to_next_attempt": 0,
        },
        "last_packet": {
            "raw": "14 00 91 01 85 01 3f 00 fc ff 57",
            "decoded": {
                "battery": 87,
                "ambient_a": 401,
                "ambient_b": 389,
                "probe_p1": 63,
                "probe_p2": 65532,
                "probe_p1_connected": True,
                "probe_p2_connected": False,
                "eco_mode": False,
                "temperature_unit": "C",
            },
        },
    }


async def test_disconnected(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.drop()

    diagnostics = await async_get_config_entry_diagnostics(hass, init_integration)

    assert diagnostics["connection"]["connected"] is False
    assert diagnostics["last_packet"] is None
