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

from .conftest import FakeHub, packet, settle


def coordinator_of(
    hass: HomeAssistant, entry: MockConfigEntry
) -> OoniConnectCoordinator:
    return hass.data[DOMAIN][entry.entry_id]


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> OoniConnectCoordinator:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    return coordinator_of(hass, entry)


async def wait(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int
) -> None:
    """Let ``seconds`` pass.

    The coordinator updates every 60 seconds, plus a random fraction of a
    second: 61 seconds always include an update.
    """
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await settle(hass)


async def test_the_readings_are_dropped_when_the_connection_is_lost(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    coordinator = coordinator_of(hass, init_integration)
    hub.send(packet())
    await settle(hass)
    assert coordinator.data is not None

    hub.drop()

    assert coordinator.client is None
    assert coordinator.data is None


async def test_reconnects_at_the_next_update(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    init_integration: MockConfigEntry,
    hub: FakeHub,
) -> None:
    coordinator = coordinator_of(hass, init_integration)
    hub.drop()

    await wait(hass, freezer, 61)

    assert hub.establish.await_count == 2
    assert coordinator.is_connected


async def test_reconnects_as_soon_as_the_hub_advertises(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> None:
    hub.in_range = False
    coordinator = await setup(hass, config_entry)
    hub.in_range = True

    # The hub is turned on: no wait for the next update.
    hub.advertise()
    await settle(hass)

    assert hub.establish.await_count == 1
    assert coordinator.is_connected


async def test_a_hub_out_of_range_is_looked_up_at_every_update(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
) -> None:
    hub.in_range = False
    coordinator = await setup(hass, config_entry)

    await wait(hass, freezer, 61)
    hub.in_range = True
    await wait(hass, freezer, 61)

    assert hub.establish.await_count == 1
    assert coordinator.is_connected


async def test_no_new_attempt_while_connected(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    init_integration: MockConfigEntry,
    hub: FakeHub,
) -> None:
    hub.advertise()
    await wait(hass, freezer, 61)
    await wait(hass, freezer, 61)

    assert hub.establish.await_count == 1


async def test_a_connection_that_bleak_reports_down(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    init_integration: MockConfigEntry,
    hub: FakeHub,
) -> None:
    coordinator = coordinator_of(hass, init_integration)
    hub.send(packet())
    await settle(hass)
    # Down without a disconnected callback.
    hub.client.is_connected = False
    hub.failure = BleakError("timeout")

    await wait(hass, freezer, 61)

    assert coordinator.client is None
    assert coordinator.data is None
    assert hub.establish.await_count == 2


async def test_retries_60_seconds_after_a_failed_attempt(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
) -> None:
    hub.failure = BleakError("timeout")
    coordinator = await setup(hass, config_entry)
    hub.failure = None

    assert coordinator.seconds_to_next_attempt == 60
    # An advertisement does not start an attempt before the end of the wait.
    freezer.tick(timedelta(seconds=59))
    hub.advertise()
    await settle(hass)
    assert hub.establish.await_count == 1

    # The timer does, without waiting for an update or an advertisement.
    await wait(hass, freezer, 1)

    assert hub.establish.await_count == 2
    assert coordinator.is_connected
    assert coordinator.seconds_to_next_attempt == 0


async def test_retries_5_minutes_later_without_a_free_connection_slot(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
    caplog: pytest.LogCaptureFixture,
) -> None:
    hub.failure = BleakOutOfConnectionSlotsError("no slot")
    coordinator = await setup(hass, config_entry)
    hub.failure = None

    assert "no free Bluetooth connection slot (no slot)" in caplog.text
    assert coordinator.seconds_to_next_attempt == 300
    for _ in range(4):
        await wait(hass, freezer, 61)
    freezer.tick(timedelta(seconds=55))
    hub.advertise()
    await settle(hass)
    assert hub.establish.await_count == 1

    await wait(hass, freezer, 1)

    assert hub.establish.await_count == 2
    assert coordinator.is_connected


async def test_an_attempt_cancels_the_pending_retry(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
) -> None:
    hub.failure = BleakError("timeout")
    coordinator = await setup(hass, config_entry)
    hub.failure = None
    await wait(hass, freezer, 60)
    assert coordinator.is_connected
    hub.drop()

    # The reconnection at the next update is the only attempt.
    await wait(hass, freezer, 61)
    await wait(hass, freezer, 61)

    assert hub.establish.await_count == 3
    assert coordinator.is_connected


async def test_callbacks_of_an_older_connection_are_ignored(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    init_integration: MockConfigEntry,
    hub: FakeHub,
) -> None:
    coordinator = coordinator_of(hass, init_integration)
    old = hub.client
    old_notify = hub.notify
    old_disconnected = hub.disconnected_callback
    # Down for bleak, without a callback; the next connection is a new one.
    old.is_connected = False
    hub.client = hub.new_client()

    await wait(hass, freezer, 61)

    old.disconnect.assert_awaited_once()
    assert coordinator.client.bleak_client is hub.client
    hub.send(packet(ambient_a=420))
    await settle(hass)

    # The old connection reports late: nothing changes.
    assert old_disconnected is not None
    old_disconnected(old)
    old_notify(None, bytearray(packet(ambient_a=999)))
    await settle(hass)

    assert coordinator.is_connected
    assert coordinator.data.ambient_a == 420
    assert hub.establish.await_count == 2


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

    assert coordinator.connecting
    hub.advertise()
    freezer.tick(timedelta(seconds=120))
    await coordinator.async_refresh()

    assert hub.establish.await_count == 1
    release.set()
    await settle(hass)
    assert coordinator.is_connected
    assert not coordinator.connecting


async def test_the_hub_drops_the_connection_while_subscribing(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> None:
    async def drop(*args: object) -> None:
        hub.client.is_connected = False

    hub.client.start_notify = AsyncMock(side_effect=drop)

    coordinator = await setup(hass, config_entry)

    assert coordinator.client is None
    assert round(coordinator.seconds_to_next_attempt) == 60


async def test_the_notifications_cannot_start(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> None:
    hub.client.start_notify = AsyncMock(side_effect=BleakError("no characteristic"))

    coordinator = await setup(hass, config_entry)

    assert coordinator.client is None
    # The half-open connection is closed, not left holding the hub.
    hub.client.disconnect.assert_awaited_once()


async def test_a_failure_is_a_warning_once(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    config_entry: MockConfigEntry,
    hub: FakeHub,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    hub.failure = BleakError("timeout")
    await setup(hass, config_entry)
    await wait(hass, freezer, 61)

    failures = [r for r in caplog.records if "Cannot connect" in r.message]
    assert [r.levelno for r in failures] == [logging.WARNING, logging.DEBUG]
    assert "BleakError: timeout" in failures[0].message

    hub.failure = None
    await wait(hass, freezer, 61)
    hub.drop()
    hub.failure = BleakError("timeout")
    caplog.clear()
    await wait(hass, freezer, 61)

    failures = [r for r in caplog.records if "Cannot connect" in r.message]
    assert [r.levelno for r in failures] == [logging.WARNING]


async def test_undecodable_packets_are_ignored(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hub: FakeHub,
    caplog: pytest.LogCaptureFixture,
) -> None:
    coordinator = coordinator_of(hass, init_integration)

    hub.send(b"\x14\x00\x91\x01")
    await settle(hass)

    assert coordinator.data is None
    assert "Failed to decode" in caplog.text

    hub.send(packet())
    await settle(hass)

    assert coordinator.data.ambient_a == 401


async def test_unload_while_subscribing_closes_the_connection(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
) -> None:
    subscribing = asyncio.Event()

    async def hang(*args: object) -> None:
        subscribing.set()
        await asyncio.Event().wait()

    hub.client.start_notify = AsyncMock(side_effect=hang)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await subscribing.wait()
    coordinator = coordinator_of(hass, config_entry)

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await settle(hass)

    # Connected, never subscribed: the hub must not stay connected.
    hub.client.disconnect.assert_awaited_once()
    assert not hub.client.is_connected
    assert coordinator.client is None


async def test_unload_lets_a_running_attempt_end_and_closes_it(
    hass: HomeAssistant, config_entry: MockConfigEntry, hub: FakeHub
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

    unload = hass.async_create_task(
        hass.config_entries.async_unload(config_entry.entry_id)
    )
    await asyncio.sleep(0.01)
    release.set()
    assert await unload
    await settle(hass)

    hub.client.disconnect.assert_awaited_once()
    assert coordinator.client is None


async def test_shutdown_cancels_an_attempt_that_does_not_end(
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
    coordinator = coordinator_of(hass, config_entry)
    task = coordinator._connection_task

    await coordinator.async_shutdown()

    assert task is not None
    assert task.cancelled()
    assert coordinator.client is None


async def test_nothing_happens_after_the_unload(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    coordinator = coordinator_of(hass, init_integration)
    notify = hub.notify

    assert await hass.config_entries.async_unload(init_integration.entry_id)
    notify(None, bytearray(packet()))
    await settle(hass)

    assert coordinator.data is None


async def test_unload_ignores_disconnect_errors(
    hass: HomeAssistant, init_integration: MockConfigEntry, hub: FakeHub
) -> None:
    hub.client.disconnect.side_effect = BleakError("gone")

    assert await hass.config_entries.async_unload(init_integration.entry_id)
    await settle(hass)

    hub.client.disconnect.assert_awaited()
