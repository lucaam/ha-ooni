import logging
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
    SensorEntityDescription,
)
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Raw temperature values at or above this are "no reading" sentinels from the hub.
NO_READING_THRESHOLD = 0xFF00

SENSOR_TYPES: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="battery",
        name="Battery",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="ambient_a",
        name="Ambient Temperature A",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="ambient_b",
        name="Ambient Temperature B",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="probe_p1",
        name="Probe 1",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="probe_p2",
        name="Probe 2",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)

async def async_setup_entry(hass, entry, async_add_entities):
    """Set up sensors."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        OoniTemperatureSensor(coordinator, description)
        for description in SENSOR_TYPES
    )

class OoniTemperatureSensor(CoordinatorEntity, SensorEntity):
    """Represents an Ooni sensor."""

    def __init__(self, coordinator, description):
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.address}_{description.key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.address)},
            "name": getattr(coordinator, "device_name", "Ooni Hub"),
            "manufacturer": "Ooni",
        }

    @property
    def native_value(self):
        """Return the sensor value as received from the device."""
        if not self.coordinator.data:
            return None

        val = getattr(self.coordinator.data, self.entity_description.key, None)

        # For temperature_unit, extract the string value (C/F)
        if self.entity_description.key == "temperature_unit" and val is not None:
            return getattr(val, "value", str(val))

        # The hub sends values near 0xFFFF (e.g. 65532) when a channel has no
        # reading. Report them as unknown instead of a 65532 °C temperature.
        if (
            self.entity_description.device_class == SensorDeviceClass.TEMPERATURE
            and isinstance(val, (int, float))
            and val >= NO_READING_THRESHOLD
        ):
            return None

        return val
