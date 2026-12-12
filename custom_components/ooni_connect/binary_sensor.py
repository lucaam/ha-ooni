"""The connection, probe and eco mode states of the Ooni Connect hub."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import OoniEntity

#: The binary sensor of the Bluetooth connection itself.
CONNECTION = "status_connected"

# Never change the keys: they are in the unique ids of the entities.
BINARY_SENSORS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key=CONNECTION,
        translation_key=CONNECTION,
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
    ),
    BinarySensorEntityDescription(
        key="probe_p1_connected",
        translation_key="probe_p1_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
    ),
    BinarySensorEntityDescription(
        key="probe_p2_connected",
        translation_key="probe_p2_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
    ),
    BinarySensorEntityDescription(
        key="eco_mode",
        translation_key="eco_mode",
        device_class=BinarySensorDeviceClass.POWER,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the binary sensors of a hub."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        OoniBinarySensor(coordinator, description) for description in BINARY_SENSORS
    )


class OoniBinarySensor(OoniEntity, BinarySensorEntity):
    """A state of the hub, or its Bluetooth connection."""

    entity_description: BinarySensorEntityDescription

    @property
    def is_on(self) -> bool | None:
        """The state; for the connection, whether it is up."""
        if self.entity_description.key == CONNECTION:
            return self.coordinator.is_connected
        value = getattr(self.coordinator.data, self.entity_description.key, None)
        return None if value is None else bool(value)

    @property
    def available(self) -> bool:
        """The connection sensor is always available: off when disconnected."""
        if self.entity_description.key == CONNECTION:
            return True
        return super().available
