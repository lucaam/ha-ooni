"""The temperature and battery sensors."""

import pytest
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ooni_connect.const import DOMAIN

from .conftest import ADDRESS, NO_READING, FakeHub, packet, settle
from .helpers import state

SENSORS = ("battery", "ambient_a", "ambient_b", "probe_p1", "probe_p2")
#: The entity ids of an installation created by the first versions, whose
#: entities had German names (automations and dashboards use them).
LEGACY_ENTITY_IDS = {
    "battery": "sensor.batterie",
    "ambient_a": "sensor.umgebungstemperatur_a",
    "ambient_b": "sensor.umgebungstemperatur_b",
    "probe_p1": "sensor.sonde_1",
    "probe_p2": "sensor.sonde_2",
}


async def test_unique_ids_keep_the_entity_ids_of_existing_installations(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    registry = er.async_get(hass)
    unique_ids = {
        entry.unique_id
        for entry in er.async_entries_for_config_entry(
            registry, init_integration.entry_id
        )
        if entry.domain == "sensor"
    }

    assert unique_ids == {f"{ADDRESS}_{key}" for key in SENSORS}


async def test_existing_entity_ids_are_kept(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> None:
    registry = er.async_get(hass)
    for key, entity_id in LEGACY_ENTITY_IDS.items():
        registry.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{ADDRESS}_{key}",
            config_entry=config_entry,
            suggested_object_id=entity_id.split(".")[1],
        )

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await settle(hass)
    hub.send(packet(ambient_a=455))
    await settle(hass)

    for key, entity_id in LEGACY_ENTITY_IDS.items():
        assert registry.async_get_entity_id("sensor", DOMAIN, f"{ADDRESS}_{key}") == (
            entity_id
        )
    assert hass.states.get("sensor.umgebungstemperatur_a").state == "455"


async def test_names(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    names = {
        key: state(hass, "sensor", key).attributes["friendly_name"] for key in SENSORS
    }

    assert names == {
        "battery": "Ooni_DT_Hub Battery",
        "ambient_a": "Ooni_DT_Hub Ambient temperature A",
        "ambient_b": "Ooni_DT_Hub Ambient temperature B",
        "probe_p1": "Ooni_DT_Hub Probe 1",
        "probe_p2": "Ooni_DT_Hub Probe 2",
    }


async def test_unavailable_until_the_first_packet(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    for key in SENSORS:
        assert state(hass, "sensor", key).state == STATE_UNAVAILABLE


async def test_values_of_a_packet(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(ambient_a=455, ambient_b=430, probe_p1=72, battery=64))
    await settle(hass)

    ambient_a = state(hass, "sensor", "ambient_a")
    assert ambient_a.state == "455"
    assert ambient_a.attributes["unit_of_measurement"] == UnitOfTemperature.CELSIUS
    assert ambient_a.attributes["device_class"] == "temperature"
    assert ambient_a.attributes["state_class"] == "measurement"
    assert state(hass, "sensor", "ambient_b").state == "430"
    assert state(hass, "sensor", "probe_p1").state == "72"
    battery = state(hass, "sensor", "battery")
    assert battery.state == "64"
    assert battery.attributes["unit_of_measurement"] == "%"
    assert battery.attributes["device_class"] == "battery"


@pytest.mark.parametrize("raw", [NO_READING, 0xFF00, 0xFFFF])
async def test_a_channel_without_reading_is_unknown(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub, raw: int
) -> None:
    hub.send(packet(ambient_b=raw, probe_p1=raw, probe_p2=raw))
    await settle(hass)

    assert state(hass, "sensor", "ambient_a").state == "401"
    for key in ("ambient_b", "probe_p1", "probe_p2"):
        assert state(hass, "sensor", key).state == STATE_UNKNOWN


async def test_the_highest_real_reading_is_kept(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(ambient_a=0xFEFF))
    await settle(hass)

    assert state(hass, "sensor", "ambient_a").state == str(0xFEFF)


async def test_the_battery_is_not_a_temperature(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(battery=255))
    await settle(hass)

    assert state(hass, "sensor", "battery").state == "255"


async def test_no_stale_reading_while_disconnected(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(ambient_a=401))
    await settle(hass)
    assert state(hass, "sensor", "ambient_a").state == "401"

    # The hub is turned off: unavailable at once, not 401 °C for days.
    hub.drop()
    await settle(hass)

    for key in SENSORS:
        assert state(hass, "sensor", key).state == STATE_UNAVAILABLE

    # Back: still unavailable until the hub sends a reading.
    hub.advertise()
    await settle(hass)
    assert state(hass, "sensor", "ambient_a").state == STATE_UNAVAILABLE

    hub.send(packet(ambient_a=25))
    await settle(hass)
    assert state(hass, "sensor", "ambient_a").state == "25"


async def test_device(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    devices = dr.async_entries_for_config_entry(
        dr.async_get(hass), init_integration.entry_id
    )

    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, ADDRESS)}
    assert device.connections == {(dr.CONNECTION_BLUETOOTH, ADDRESS)}
    assert device.name == "Ooni_DT_Hub"
    assert device.manufacturer == "Ooni"
    assert device.model == "Connect Digital Temperature Hub"
