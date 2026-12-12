"""The temperature and battery sensors."""

import pytest
from homeassistant.const import STATE_UNKNOWN, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ooni_connect.const import DOMAIN

from .conftest import ADDRESS, NO_READING, FakeHub, packet
from .helpers import state

SENSORS = ("battery", "ambient_a", "ambient_b", "probe_p1", "probe_p2")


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


async def test_no_value_before_the_first_packet(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    for key in SENSORS:
        assert state(hass, "sensor", key).state == STATE_UNKNOWN


async def test_values_of_a_packet(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(ambient_a=455, ambient_b=430, probe_p1=72, battery=64))
    await hass.async_block_till_done()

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
    await hass.async_block_till_done()

    assert state(hass, "sensor", "ambient_a").state == "401"
    for key in ("ambient_b", "probe_p1", "probe_p2"):
        assert state(hass, "sensor", key).state == STATE_UNKNOWN


async def test_the_highest_real_reading_is_kept(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(ambient_a=0xFEFF))
    await hass.async_block_till_done()

    assert state(hass, "sensor", "ambient_a").state == str(0xFEFF)


async def test_the_battery_is_not_a_temperature(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.send(packet(battery=255))
    await hass.async_block_till_done()

    assert state(hass, "sensor", "battery").state == "255"


async def test_device(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    devices = dr.async_entries_for_config_entry(
        dr.async_get(hass), init_integration.entry_id
    )

    assert len(devices) == 1
    assert devices[0].identifiers == {(DOMAIN, ADDRESS)}
    assert devices[0].name == "Ooni_DT_Hub"
    assert devices[0].manufacturer == "Ooni"
