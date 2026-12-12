"""The connection to the Ooni Connect hub (Bluetooth Low Energy).

The hub pushes its readings as notifications over a connection, and accepts a
single connection: the coordinator holds it. Its 60 second "update" does not
poll the hub, it only starts a connection attempt in the background when the
hub is disconnected; an advertisement of the hub starts one at once. Failed
attempts wait before the next one (longer when a Bluetooth proxy has no free
connection slot), which a timer starts.

Every attempt has a generation: the callbacks of an older connection (a late
disconnect, a packet) are ignored, so that they never touch the current one.

``data`` is the last packet while connected, and None from the moment the
connection is lost: the entities are unavailable instead of showing the last
reading of a hub that is off.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from datetime import datetime
from functools import partial

from bleak_retry_connector import BleakOutOfConnectionSlotsError
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
    async_ble_device_from_address,
    async_register_callback,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    CONNECT_MAX_ATTEMPTS,
    DOMAIN,
    MIN_RETRY_INTERVAL,
    OUT_OF_SLOTS_RETRY_INTERVAL,
    SHUTDOWN_TIMEOUT,
    UPDATE_INTERVAL,
)
from .ooni_connect_bluetooth.client import Client
from .ooni_connect_bluetooth.packets import Packet, PacketNotify

_LOGGER = logging.getLogger(__name__)


class OoniConnectCoordinator(DataUpdateCoordinator[PacketNotify | None]):
    """Holds the Bluetooth connection to a hub and its last packet."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, address: str, name: str
    ) -> None:
        """Initialize the coordinator of the hub at ``address``."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.address = address
        self.device_name = name
        self.client: Client | None = None
        self._connection_task: asyncio.Task[None] | None = None
        self._connecting = False
        #: time.monotonic() before which no connection is attempted.
        self._next_attempt = float("-inf")
        #: The retry after a failed attempt.
        self._unsub_retry: CALLBACK_TYPE | None = None
        #: The attempt the current connection comes from (see the docstring).
        self._generation = 0
        #: A failed attempt was logged as a warning: the next ones are debug.
        self._failure_logged = False
        self._stopping = False

    @property
    def is_connected(self) -> bool:
        """Whether the Bluetooth connection to the hub is up."""
        return self.client is not None and self.client.is_connected

    @property
    def connecting(self) -> bool:
        """Whether a connection attempt is running."""
        return self._connecting

    @property
    def seconds_to_next_attempt(self) -> float:
        """How long the next connection attempt waits (0: none pending)."""
        return max(0.0, self._next_attempt - time.monotonic())

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Connect as soon as the hub advertises; returns the unsubscribe."""
        return async_register_callback(
            self.hass,
            self._async_advertisement,
            BluetoothCallbackMatcher(address=self.address, connectable=True),
            BluetoothScanningMode.PASSIVE,
        )

    @callback
    def _async_advertisement(
        self, _info: BluetoothServiceInfoBleak, _change: BluetoothChange
    ) -> None:
        """The hub advertises: it is on and in range."""
        self._async_connect_if_needed()

    @callback
    def _async_connect_if_needed(self) -> None:
        """Start a connection attempt unless connected, connecting or waiting."""
        if (
            self._stopping
            or self._connecting
            or self.is_connected
            or time.monotonic() < self._next_attempt
        ):
            return
        self._cancel_retry()
        # Set the flag before creating the task: a second call (another
        # advertisement, the next update) does not start a second attempt.
        self._connecting = True
        self._generation += 1
        self._connection_task = self.config_entry.async_create_background_task(
            self.hass,
            self._connect(self._generation),
            f"{DOMAIN} connect {self.address}",
        )

    @callback
    def _async_retry(self, _now: datetime) -> None:
        """The wait after a failed attempt is over."""
        self._unsub_retry = None
        self._next_attempt = float("-inf")
        self._async_connect_if_needed()

    def _cancel_retry(self) -> None:
        if self._unsub_retry is not None:
            self._unsub_retry()
            self._unsub_retry = None

    @callback
    def _handle_packet(self, generation: int, packet: Packet) -> None:
        """A packet notified by the hub."""
        if self._stopping or generation != self._generation:
            return
        _LOGGER.debug("Packet from %s: %s", self.address, packet)
        self.async_set_updated_data(packet)

    @callback
    def _on_disconnected(self, generation: int) -> None:
        """The connection is lost: drop the readings, reconnect later."""
        if generation != self._generation:
            # An older connection, already replaced.
            return
        self.client = None
        if self._stopping:
            return
        # Expected whenever the hub is turned off: not a warning.
        _LOGGER.info("Connection to the Ooni hub %s lost", self.address)
        # Entities go unavailable now, not at the next update; the connection
        # sensor turns off.
        self.async_set_updated_data(None)

    async def _async_update_data(self) -> PacketNotify | None:
        """Start a connection attempt if needed; the readings while connected."""
        if self.is_connected:
            return self.data
        if self.client is not None:
            # Down for bleak, without a disconnect callback: close it anyway
            # and ignore its callbacks from now on.
            stale, self.client = self.client, None
            self._generation += 1
            self.config_entry.async_create_background_task(
                self.hass, self._close(stale), f"{DOMAIN} close {self.address}"
            )
        self._async_connect_if_needed()
        return None

    @staticmethod
    async def _close(client: Client) -> None:
        """Close a connection, whatever its state."""
        with contextlib.suppress(Exception):
            await client.disconnect()

    async def _connect(self, generation: int) -> None:
        """One connection attempt, in the background."""
        # A real attempt (the hub was in the scanner) waits before the next
        # one; a hub out of range is looked up again at the next update or
        # advertisement.
        wait: float | None = None
        try:
            device = async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            if device is None:
                _LOGGER.debug("Ooni hub %s not in range", self.address)
                return
            wait = MIN_RETRY_INTERVAL
            _LOGGER.debug("Connecting to the Ooni hub %s", self.address)
            client = await Client.connect(
                device,
                notify_callback=partial(self._handle_packet, generation),
                disconnected_callback=partial(self._on_disconnected, generation),
                max_attempts=CONNECT_MAX_ATTEMPTS,
            )
            if not client.is_connected:
                self._log_failure("the hub dropped the connection")
                return
            if self._stopping:
                # Unloading: the shutdown waits for this attempt to end.
                await self._close(client)
                return
            self.client = client
            wait = None
            self._failure_logged = False
            _LOGGER.info("Connected to the Ooni hub %s", self.address)
            # The connection sensor turns on now; readings follow.
            self.async_update_listeners()
        except BleakOutOfConnectionSlotsError as err:
            wait = OUT_OF_SLOTS_RETRY_INTERVAL
            self._log_failure(f"no free Bluetooth connection slot ({err})")
        except Exception as err:  # noqa: BLE001 (the Bluetooth stack raises anything)
            self._log_failure(f"{type(err).__name__}: {err}")
        finally:
            self._connecting = False
            if wait is not None:
                self._next_attempt = time.monotonic() + wait
                if not self._stopping:
                    # Advertisements trigger an attempt only when they change:
                    # a timer makes sure the next one comes.
                    self._unsub_retry = async_call_later(
                        self.hass, wait, self._async_retry
                    )

    def _log_failure(self, reason: str) -> None:
        """A failed attempt: a warning the first time, then debug."""
        level = logging.DEBUG if self._failure_logged else logging.WARNING
        self._failure_logged = True
        _LOGGER.log(
            level,
            "Cannot connect to the Ooni hub %s, retrying in the background: %s",
            self.address,
            reason,
        )

    async def async_shutdown(self) -> None:
        """Stop reconnecting and close the connection (unload, stop)."""
        self._stopping = True
        self._cancel_retry()
        await super().async_shutdown()
        task, self._connection_task = self._connection_task, None
        if task is not None and not task.done():
            # Let a running attempt end: it closes its own connection. A task
            # cancelled while subscribing would leave the hub connected (and
            # unable to accept another connection).
            _done, pending = await asyncio.wait({task}, timeout=SHUTDOWN_TIMEOUT)
            if pending:
                task.cancel()
                await asyncio.wait({task}, timeout=SHUTDOWN_TIMEOUT)
        client, self.client = self.client, None
        if client is not None:
            await self._close(client)
