"""A connection to the Ooni Connect hub."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Callable

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak_retry_connector import establish_connection

from .const import MainService
from .exceptions import DecodeError
from .packets import Packet, PacketNotify
from .services import NotifyCharacteristic

_LOGGER = logging.getLogger(__name__)


class Client:
    """A connected hub: its packets go to the notify callbacks."""

    def __init__(
        self, client: BleakClient, notify_callback: Callable[[Packet], None] | None
    ) -> None:
        """Wrap a connected ``BleakClient``."""
        self.bleak_client = client
        self._notify_callbacks: list[Callable[[Packet], None]] = []
        if notify_callback:
            self._notify_callbacks.append(notify_callback)

    @property
    def is_connected(self) -> bool:
        """Whether the Bluetooth connection is up."""
        return self.bleak_client.is_connected

    def notify_callbacks(self, packet: Packet) -> None:
        """Pass a packet to every notify callback."""
        for callback in self._notify_callbacks:
            callback(packet)

    async def _start_notify(self) -> None:
        def notify_data(_char: BleakGATTCharacteristic, data: bytearray) -> None:
            try:
                packet_data = NotifyCharacteristic.decode(data)
                packet = PacketNotify.decode(packet_data)
            except DecodeError as exc:
                # FIX: previously `packet` stayed unbound here and the code fell
                # through to notify_callbacks(packet), raising NameError inside
                # the BLE notify handler. Bail out cleanly instead.
                _LOGGER.error("Failed to decode %s: %s", data, exc)  # noqa: TRY400
                return

            _LOGGER.debug("Notify: %s", packet)
            self.notify_callbacks(packet)

        await self.bleak_client.start_notify(MainService.notify.uuid, notify_data)

    @staticmethod
    async def connect(
        device: BLEDevice,
        notify_callback: Callable[[Packet], None] | None = None,
        disconnected_callback: Callable[[], None] | None = None,
        max_attempts: int = 3,
    ) -> Client:
        """Connect to ``device`` and start the notifications."""

        def _disconnected_callback(client: BleakClient) -> None:
            _LOGGER.info("Device disconnected %s", client.address)
            if disconnected_callback:
                disconnected_callback()

        # max_attempts is forwarded to bleak-retry-connector. Keeping it low
        # avoids exhausting an ESPHome proxy's connection slots in a single run.
        bleak_client = await establish_connection(
            BleakClient,
            device=device,
            name="Ooni Connect Connection",
            disconnected_callback=_disconnected_callback,
            max_attempts=max_attempts,
        )
        try:
            client = Client(bleak_client, notify_callback)
            await client._start_notify()
        except BaseException:
            # FIX: previously this swallowed the error (`pass`) and returned a
            # client wrapping an already-disconnected BleakClient. Re-raise so
            # the caller (e.g. the Home Assistant coordinator) can retry.
            # Also when cancelled (BaseException): the device accepts a single
            # connection, which must not stay open.
            with contextlib.suppress(Exception):
                await bleak_client.disconnect()
            raise
        return client

    async def disconnect(self) -> None:
        """Close the Bluetooth connection."""
        await self.bleak_client.disconnect()
