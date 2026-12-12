"""The packets the Ooni Connect hub notifies."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Self

from .exceptions import DecodeError

# --- Minimum bytes the notify payload must contain ---------------------------
# decode() reads flag=data[0], ambient_a=data[2:4], ambient_b=data[4:6],
# probe_p1=data[6:8], probe_p2=data[8:10], battery=data[10].
# The highest index accessed is 10, so we need at least 11 bytes.
_MIN_NOTIFY_LEN = 11


def from_scaled_nullable(data: bytes, scale: float, null: int) -> float | None:
    """A big-endian integer divided by ``scale``; None for ``null``."""
    if (value := from_nullable(data, null)) is None:
        return None
    return value / scale


def to_scaled_nullable(
    data: float | None, length: int, scale: float, null: int
) -> bytes:
    """The inverse of ``from_scaled_nullable``."""
    if data is None:
        return null.to_bytes(length, "big")
    return round(data * scale).to_bytes(length, "big")


def from_nullable(data: bytes, null: int) -> int | None:
    """A big-endian integer; None for ``null``."""
    value = int.from_bytes(data, "big")
    if value == null:
        return None
    return value


def from_nullable_enum(data: bytes, enum: type[IntEnum], null: int) -> int | None:
    """A member of ``enum`` (the integer if it has none); None for ``null``."""
    if (value := from_nullable(data, null)) is None:
        return None
    try:
        return enum(value)
    except ValueError:
        return value


def to_nullable(data: int | None, length: int, null: int) -> bytes:
    """The inverse of ``from_nullable``."""
    if data is None:
        return null.to_bytes(length, "big")
    return data.to_bytes(length, "big")


@dataclass
class Packet:
    """A packet of the protocol."""

    @classmethod
    def decode(cls, data: bytes) -> Self:
        """Decode a packet."""
        raise NotImplementedError

    def encode(self) -> bytes:
        """Encode the packet."""
        raise NotImplementedError


# FIX: `@dataclass` on an Enum is a no-op (and conceptually wrong); a plain
# string enum is what's intended here.
class TemperatureUnit(StrEnum):
    """The unit the hub displays."""

    CELCIUS = "C"
    FARENHEIT = "F"


@dataclass
class PacketNotify(Packet):
    """The measurements, notified by the hub."""

    battery: int
    ambient_a: int
    ambient_b: int
    probe_p1: int
    probe_p2: int
    probe_p1_connected: bool = False
    probe_p2_connected: bool = False
    eco_mode: bool = False
    temperature_unit: TemperatureUnit = field(
        default_factory=lambda: TemperatureUnit.CELCIUS
    )
    #: The notification as received (diagnostics: the meaning of the flag bits
    #: and of the other bytes is not fully known).
    raw: bytes = field(default=b"", repr=False, compare=False)

    @classmethod
    def decode(cls, data: bytes) -> Self:
        """Decode a notification.

        The temperatures are the raw unsigned 16-bit values (little endian):
        degrees as the hub displays them, or a value near 0xFFFF when a
        channel has no reading (the sensor platform reports those as
        unknown).
        """
        # FIX: the previous check was `< 6`, but decode reads up to data[10].
        # A 6-10 byte payload raised struct.error / IndexError instead of a
        # DecodeError, which then crashed the notify handler in client.py.
        if len(data) < _MIN_NOTIFY_LEN:
            msg = "Packet too short"
            raise DecodeError(msg)

        flag = data[0]  # e.g. 0x14
        ambient_a = struct.unpack("<H", data[2:4])[0]
        ambient_b = struct.unpack("<H", data[4:6])[0]
        probe_p1 = struct.unpack("<H", data[6:8])[0]
        probe_p2 = struct.unpack("<H", data[8:10])[0]
        battery = data[10]  # battery percentage

        probe_p1_connected = (flag & 0x04) >> 2
        probe_p2_connected = (flag & 0x08) >> 3
        eco_mode = (flag & 0x80) >> 7
        temperature_unit = (
            TemperatureUnit.CELCIUS if (flag & 0x10) >> 4 else TemperatureUnit.FARENHEIT
        )

        return cls(
            battery=battery,
            ambient_a=ambient_a,
            ambient_b=ambient_b,
            probe_p1=probe_p1,
            probe_p2=probe_p2,
            probe_p1_connected=bool(probe_p1_connected),
            probe_p2_connected=bool(probe_p2_connected),
            eco_mode=bool(eco_mode),
            temperature_unit=temperature_unit,
            raw=bytes(data),
        )

    @classmethod
    def request(cls) -> bytes:
        """The request of the packet: the hub only notifies it."""
        raise NotImplementedError
