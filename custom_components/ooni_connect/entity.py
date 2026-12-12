"""The base of the entities of a hub."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import OoniConnectCoordinator


class OoniEntity(CoordinatorEntity[OoniConnectCoordinator]):
    """An entity of the hub, named after its translation key."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: OoniConnectCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity of ``description``."""
        super().__init__(coordinator)
        self.entity_description = description
        # Never change it: the entity ids of every installation depend on it.
        self._attr_unique_id = f"{coordinator.address}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address)},
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            name=coordinator.device_name,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )

    @property
    def available(self) -> bool:
        """Available while connected to the hub and holding its readings.

        The readings are dropped when the connection is lost: no entity keeps
        showing the last reading of a hub that is off.
        """
        return (
            super().available
            and self.coordinator.is_connected
            and self.coordinator.data is not None
        )
