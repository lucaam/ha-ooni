"""The GATT service of the Ooni Connect hub."""

from dataclasses import dataclass
from typing import ClassVar

# FIX: the upstream file imported NotifyCharacteristic via the absolute path
# `from ooni_connect_bluetooth.services import ...`, which breaks once the
# package is vendored under a different import path. Use a relative import.
from .services import NotifyCharacteristic, Service


class MainService(Service):
    """The service that notifies the measurements."""

    uuid = "0000cee0-0000-1000-8000-00805f9b34fb"
    notify = NotifyCharacteristic()  # pylint: disable=no-value-for-parameter


@dataclass
class ManufacturerData:
    """The manufacturer data of the advertisements (nothing decoded yet)."""

    company: ClassVar[int] = 0x879A

    @staticmethod
    def decode(_data: bytes) -> "ManufacturerData":
        """Decode the manufacturer data of an advertisement."""
        return ManufacturerData()
