"""The connection, probe and eco mode binary sensors."""

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from .conftest import ADDRESS, CELSIUS, ECO, PROBE_1, PROBE_2, FakeHub, packet, settle
from .helpers import state

BINARY_SENSORS = (
    "status_connected",
    "probe_p1_connected",
    "probe_p2_connected",
    "eco_mode",
)
STATES = ("probe_p1_connected", "probe_p2_connected", "eco_mode")


async def test_unique_ids_keep_the_entity_ids_of_existing_installations(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    registry = er.async_get(hass)
    unique_ids = {
        entry.unique_id
        for entry in er.async_entries_for_config_entry(
            registry, init_integration.entry_id
        )
        if entry.domain == "binary_sensor"
    }

    assert unique_ids == {f"{ADDRESS}_{key}" for key in BINARY_SENSORS}


async def test_names(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    names = {
        key: state(hass, "binary_sensor", key).attributes["friendly_name"]
        for key in BINARY_SENSORS
    }

    assert names == {
        "status_connected": "Ooni_DT_Hub Bluetooth connection",
        "probe_p1_connected": "Ooni_DT_Hub Probe 1 connected",
        "probe_p2_connected": "Ooni_DT_Hub Probe 2 connected",
        "eco_mode": "Ooni_DT_Hub Eco mode",
    }


async def test_connected_before_the_first_packet(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    connection = state(hass, "binary_sensor", "status_connected")
    assert connection.state == STATE_ON
    assert connection.attributes["device_class"] == "connectivity"
    for key in STATES:
        assert state(hass, "binary_sensor", key).state == STATE_UNAVAILABLE


async def test_flags_of_a_packet(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(flags=CELSIUS | PROBE_2 | ECO))
    await settle(hass)

    assert state(hass, "binary_sensor", "probe_p1_connected").state == STATE_OFF
    assert state(hass, "binary_sensor", "probe_p2_connected").state == STATE_ON
    assert state(hass, "binary_sensor", "eco_mode").state == STATE_ON

    hub.send(packet(flags=CELSIUS | PROBE_1))
    await settle(hass)

    assert state(hass, "binary_sensor", "probe_p1_connected").state == STATE_ON
    assert state(hass, "binary_sensor", "probe_p2_connected").state == STATE_OFF
    assert state(hass, "binary_sensor", "eco_mode").state == STATE_OFF


async def test_the_connection_sensor_stays_available_when_out_of_range(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> None:
    hub.in_range = False
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await settle(hass)

    assert state(hass, "binary_sensor", "status_connected").state == STATE_OFF
    for key in STATES:
        assert state(hass, "binary_sensor", key).state == STATE_UNAVAILABLE


async def test_the_connection_sensor_turns_off_as_soon_as_the_connection_is_lost(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(flags=CELSIUS | PROBE_1 | ECO))
    await settle(hass)

    hub.drop()
    await settle(hass)

    assert state(hass, "binary_sensor", "status_connected").state == STATE_OFF
    for key in STATES:
        assert state(hass, "binary_sensor", key).state == STATE_UNAVAILABLE


async def test_the_connection_sensor_turns_on_as_soon_as_connected(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
) -> None:
    hub.in_range = False
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await settle(hass)
    assert state(hass, "binary_sensor", "status_connected").state == STATE_OFF

    hub.in_range = True
    # The update that starts the connection attempt, not a later one.
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await settle(hass)

    assert state(hass, "binary_sensor", "status_connected").state == STATE_ON
