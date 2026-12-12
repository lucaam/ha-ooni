"""The Bluetooth connection: reconnection, backoff and lost connections."""

import asyncio
import logging
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from bleak.exc import BleakError
from bleak_retry_connector import BleakOutOfConnectionSlotsError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.ooni_connect.const import DOMAIN
from custom_components.ooni_connect.coordinator import OoniConnectCoordinator

from .conftest import FakeHub, packet


def coordinator_of(
    hass: HomeAssistant, entry: MockConfigEntry
) -> OoniConnectCoordinator:
    return hass.data[DOMAIN][entry.entry_id]


async def poll(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int
) -> None:
    """Let ``seconds`` pass.

    The coordinator polls every 60 seconds, plus a random fraction of a
    second: 61 seconds always include a poll.
    """
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_reconnects_after_losing_the_connection(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = coordinator_of(hass, config_entry)

    hub.drop()

    assert coordinator.client is None
    assert not coordinator.is_connected

    hub.client.is_connected = True
    await poll(hass, freezer, 61)

    assert hub.establish.await_count == 2
    assert coordinator.is_connected


async def test_no_new_attempt_while_connected(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    await poll(hass, freezer, 61)
    await poll(hass, freezer, 61)

    assert hub.establish.await_count == 1


async def test_retries_while_out_of_range(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
) -> None:
    hub.in_range = False
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = coordinator_of(hass, config_entry)

    hub.in_range = True
    await poll(hass, freezer, 61)

    assert hub.establish.await_count == 1
    assert coordinator.is_connected


async def test_waits_between_attempts(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
) -> None:
    hub.in_range = False
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = coordinator_of(hass, config_entry)
    hub.in_range = True

    # A refresh right after the failed attempt (e.g. requested by an entity)
    # does not try again.
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    hub.establish.assert_not_awaited()


async def test_one_attempt_at_a_time(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
) -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow(*args: object, **kwargs: object) -> object:
        started.set()
        await release.wait()
        return hub.client

    hub.establish.side_effect = slow
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await started.wait()
    coordinator = coordinator_of(hass, config_entry)

    freezer.tick(timedelta(seconds=120))
    await coordinator.async_refresh()

    assert hub.establish.await_count == 1
    release.set()
    await hass.async_block_till_done()
    assert coordinator.is_connected


async def test_out_of_connection_slots(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hub: FakeHub,
    caplog: pytest.LogCaptureFixture,
) -> None:
    hub.establish.side_effect = BleakOutOfConnectionSlotsError("no slot")

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert not coordinator_of(hass, config_entry).is_connected
    assert "Proxy out of connection slots" in caplog.text


async def test_failed_connection(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hub: FakeHub,
    caplog: pytest.LogCaptureFixture,
) -> None:
    hub.establish.side_effect = BleakError("timeout")

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert not coordinator_of(hass, config_entry).is_connected
    assert "Background connection failed (BleakError)" in caplog.text


async def test_connection_dropped_while_subscribing(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hub: FakeHub,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def drop(*args: object) -> None:
        hub.client.is_connected = False

    hub.client.start_notify = AsyncMock(side_effect=drop)

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = coordinator_of(hass, config_entry)
    assert coordinator.client is None
    assert "Connection returned but device is not connected" in caplog.text


async def test_undecodable_packets_are_ignored(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hub: FakeHub,
    caplog: pytest.LogCaptureFixture,
) -> None:
    coordinator = coordinator_of(hass, init_integration)

    hub.send(b"\x14\x00\x91\x01")
    await hass.async_block_till_done()

    assert coordinator.data is None
    assert "Failed to decode" in caplog.text

    hub.send(packet())
    await hass.async_block_till_done()

    assert coordinator.data.ambient_a == 401


async def test_handles_any_update(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    coordinator = coordinator_of(hass, init_integration)
    caplog.set_level(logging.DEBUG)

    coordinator._handle_bluetooth_update(None)
    coordinator._handle_bluetooth_update(42)

    assert coordinator.data == 42


async def test_unload_cancels_a_pending_attempt(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> None:
    started = asyncio.Event()

    async def hang(*args: object, **kwargs: object) -> object:
        started.set()
        await asyncio.Event().wait()
        return hub.client  # pragma: no cover

    hub.establish.side_effect = hang
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await started.wait()
    task = coordinator_of(hass, config_entry)._connection_task

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()

    assert task is not None
    assert task.cancelled()


async def test_unload_ignores_disconnect_errors(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.client.disconnect.side_effect = BleakError("gone")

    assert await hass.config_entries.async_unload(init_integration.entry_id)
    await hass.async_block_till_done()

    hub.client.disconnect.assert_awaited()
