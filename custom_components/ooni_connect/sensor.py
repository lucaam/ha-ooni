"""The temperatures and the battery of the Ooni Connect hub."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import OoniEntity

# Raw temperature values at or above this are "no reading" sentinels from the hub.
NO_READING_THRESHOLD = 0xFF00


def _temperature(key: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        translation_key=key,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    )


# Never change the keys: they are in the unique ids of the entities.
SENSOR_TYPES: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="battery",
        translation_key="battery",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    _temperature("ambient_a"),
    _temperature("ambient_b"),
    _temperature("probe_p1"),
    _temperature("probe_p2"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensors of a hub."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        OoniTemperatureSensor(coordinator, description) for description in SENSOR_TYPES
    )


class OoniTemperatureSensor(OoniEntity, SensorEntity):
    """A temperature or the battery of the hub."""

    entity_description: SensorEntityDescription

    @property
    def native_value(self) -> int | None:
        """The value of the last packet; None for a channel without reading."""
        value: int | None = getattr(
            self.coordinator.data, self.entity_description.key, None
        )
        # The hub sends values near 0xFFFF (e.g. 65532) when a channel has no
        # reading. Report them as unknown instead of a 65532 °C temperature.
        if value is None or (
            self.entity_description.device_class is SensorDeviceClass.TEMPERATURE
            and value >= NO_READING_THRESHOLD
        ):
            return None
        return value
