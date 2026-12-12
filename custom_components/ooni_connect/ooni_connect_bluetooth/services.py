"""GATT services and characteristics, registered by UUID."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, ClassVar


def pretty_name(name: str) -> str:
    """``snake_case`` attribute name to ``Title Case``."""
    data = name.split("_")
    return " ".join(f"{part[0].upper()}{part[1:]}" for part in data)


@dataclass
class Characteristic[CharacteristicType]:
    """A GATT characteristic; every instance is registered by UUID."""

    uuid: str
    name: str = ""
    registry: ClassVar[dict[str, Characteristic[Any]]] = {}

    def __set_name__(self, _owner: type, name: str) -> None:
        """Name the characteristic after its attribute in the service."""
        self.name = pretty_name(name)

    def __post_init__(self) -> None:
        """Register the characteristic."""
        self.registry[self.uuid] = self

    @classmethod
    def decode(cls, data: bytes) -> CharacteristicType:
        """Decode the value of the characteristic."""
        msg = f"Decoding of {type(cls)} is not implemented"
        raise NotImplementedError(msg)

    @classmethod
    def encode(cls, data: CharacteristicType) -> bytes:
        """Encode a value of the characteristic."""
        msg = f"Encoding of {type(cls)} is not implemented"
        raise NotImplementedError(msg)


class Service:
    """A GATT service; every subclass is registered by UUID."""

    uuid: ClassVar[str]
    registry: ClassVar[dict[str, type[Service]]] = {}

    def __init_subclass__(cls, /, **kwargs: Any) -> None:
        """Register the service."""
        super().__init_subclass__(**kwargs)
        cls.registry[cls.uuid] = cls

    @classmethod
    def characteristics(cls) -> Iterator[Characteristic[Any]]:
        """The characteristics of the service."""
        for value in vars(cls).values():
            if isinstance(value, Characteristic):
                yield value


@dataclass
class NotifyCharacteristic(Characteristic[bytes]):
    """The characteristic that notifies the measurement packets."""

    uuid: ClassVar[str] = "69400002-b5a3-f393-e0a9-e50e24dcca99"

    @staticmethod
    def decode(data: bytes) -> bytes:
        """The packet, as received."""
        return data

    @staticmethod
    def encode(data: bytes) -> bytes:
        """The packet, as sent."""
        return data
