"""Support for MBus sensors."""
from datetime import timedelta
import logging
from typing import Any, Optional, Dict

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import (
    DOMAIN,
    CONF_SERIAL_PORT,
    CONF_BAUDRATE,
    CONF_UPDATE_INTERVAL,
    CONF_PRIMARY_ADDRESS,
    MBusRecord,
    DEVICE_CLASS_MAPPINGS,
    UNIT_MAPPINGS
)
from .mbus_device import MBusDevice

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the MBus sensor."""
    _LOGGER.debug("Setting up MBus sensor with config: %s", entry.data)
    
    device = MBusDevice(
        entry.data[CONF_SERIAL_PORT],
        entry.data[CONF_BAUDRATE],
        entry.data[CONF_PRIMARY_ADDRESS],
    )

    coordinator = MBusDataCoordinator(
        hass,
        device,
        entry.data[CONF_UPDATE_INTERVAL],
    )

    await coordinator.async_config_entry_first_refresh()
    _LOGGER.debug("Device serial number after refresh: %s", device.serial_number)
    _LOGGER.debug("Coordinator data after refresh: %s", coordinator.data)

    entities = []
    for record_id, record in coordinator.data.items():
        _LOGGER.debug("Processing record: %s = %s", record_id, record)
        entities.append(
            MBusSensor(
                coordinator,
                record_id,
                device.serial_number or "unknown",
            )
        )

    _LOGGER.debug("Created %d entities", len(entities))
    async_add_entities(entities)

class MBusDataCoordinator(DataUpdateCoordinator):
    """Class to manage fetching MBus data."""

    def __init__(
        self,
        hass: HomeAssistant,
        device: MBusDevice,
        update_interval: int,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name="MBus Reader",
            update_interval=timedelta(seconds=update_interval),
        )
        self._device = device

    async def _async_update_data(self) -> dict[str, MBusRecord]:
        """Fetch data from MBus device."""
        _LOGGER.debug("Updating MBus data")
        data = await self.hass.async_add_executor_job(self._device.update)
        _LOGGER.debug("Received data: %s", data)
        return data

class MBusSensor(CoordinatorEntity, SensorEntity):
    """Representation of an MBus sensor."""

    def __init__(
        self,
        coordinator: MBusDataCoordinator,
        record_id: str,
        serial_number: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._record_id = record_id
        self._serial_number = serial_number
        self._scale = 1.0  # Default scale

        # Get initial record
        record = coordinator.data[record_id]

        # Entity properties
        self._attr_name = record.name
        self._attr_unique_id = f"{serial_number}_{record_id}"
        self._attr_has_entity_name = True

        # Map unit and device class
        # Clean and map the unit
        if record.unit:
            unit_cleaned = record.unit.lower()
            if unit_cleaned.startswith("measureunit."):
                unit_cleaned = unit_cleaned[len("measureunit."):]
            unit_mapped = UNIT_MAPPINGS.get(unit_cleaned, unit_cleaned)
            self._attr_native_unit_of_measurement = unit_mapped
        else:
            # Handle None unit
            unit_cleaned = None
            self._attr_native_unit_of_measurement = None
        
        # Extract device class from mappings
        device_class_key = record.name.lower().replace(" ", "_")
        self._attr_device_class = DEVICE_CLASS_MAPPINGS.get(
            device_class_key, DEVICE_CLASS_MAPPINGS.get(record.unit)
        )

        # Set state class based on device class
        if self._attr_device_class in [
            SensorDeviceClass.ENERGY,
            SensorDeviceClass.VOLUME
        ]:
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        else:
            self._attr_state_class = SensorStateClass.MEASUREMENT

        _LOGGER.debug(
            "Created sensor: name=%s, unique_id=%s, unit=%s, device_class=%s",
            self._attr_name,
            self._attr_unique_id,
            self._attr_native_unit_of_measurement,
            self._attr_device_class
        )

    @property
    def native_value(self) -> Optional[float]:
        """Return the state of the sensor."""
        if self._record_id in self.coordinator.data:
            return self.coordinator.data[self._record_id].value * self._scale
        return None

    @property
    def device_info(self) -> dict[str, Any]:
        """Return device information."""
        return {
            "identifiers": {(DOMAIN, self._serial_number)},
            "name": f"MBus Meter {self._serial_number}",
            "manufacturer": self.coordinator._device.manufacturer,
            "model": "Heat Meter",
            "sw_version": self.coordinator._device.version,
        }