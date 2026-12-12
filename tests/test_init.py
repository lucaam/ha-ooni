"""Setting up and unloading a hub."""

from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ooni_connect.const import DOMAIN

from .conftest import ADDRESS, FakeHub


async def test_setup_connects_in_the_background(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    coordinator = hass.data[DOMAIN][init_integration.entry_id]

    assert init_integration.state is ConfigEntryState.LOADED
    assert coordinator.is_connected
    assert hub.establish.await_count == 1
    assert hub.establish.call_args.kwargs["device"].address == ADDRESS
    assert hub.establish.call_args.kwargs["max_attempts"] == 3
    hub.client.start_notify.assert_awaited_once()


async def test_setup_without_the_hub_in_range(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> None:
    hub.in_range = False

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    assert not hass.data[DOMAIN][config_entry.entry_id].is_connected
    hub.establish.assert_not_awaited()


async def test_unload_disconnects(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    assert await hass.config_entries.async_unload(init_integration.entry_id)
    await hass.async_block_till_done()

    assert init_integration.state is ConfigEntryState.NOT_LOADED
    assert init_integration.entry_id not in hass.data[DOMAIN]
    hub.client.disconnect.assert_awaited()


async def test_reload_connects_again(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    assert await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()

    assert init_integration.state is ConfigEntryState.LOADED
    assert hub.establish.await_count == 2
    assert hass.data[DOMAIN][init_integration.entry_id].is_connected


async def test_failed_unload_keeps_the_entry(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    with patch.object(
        hass.config_entries, "async_unload_platforms", return_value=False
    ):
        assert not await hass.config_entries.async_unload(init_integration.entry_id)

    assert init_integration.entry_id in hass.data[DOMAIN]


async def test_setup_connects_at_once_on_a_freshly_booted_host(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> None:
    # time.monotonic() counts from the boot of the host.
    with patch(
        "custom_components.ooni_connect.coordinator.time.monotonic", return_value=12.0
    ):
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

    assert hass.data[DOMAIN][config_entry.entry_id].is_connected
