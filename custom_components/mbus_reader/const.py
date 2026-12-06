"""Constants for the MBus Reader integration."""
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import (
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from dataclasses import dataclass
from typing import Final

DOMAIN: Final = "mbus_reader"

# Configuration
CONF_SERIAL_PORT = "serial_port"
CONF_BAUDRATE = "baudrate"
CONF_UPDATE_INTERVAL = "update_interval"
CONF_PRIMARY_ADDRESS = "primary_address"

# Defaults
DEFAULT_BAUDRATE = 2400
DEFAULT_UPDATE_INTERVAL = 300  # 5 minutes
DEFAULT_PRIMARY_ADDRESS = 1

# Device classes mapping
DEVICE_CLASS_MAPPINGS = {
    "energy": SensorDeviceClass.ENERGY,
    "volume": SensorDeviceClass.VOLUME,
    "power": SensorDeviceClass.POWER,
    "temperature": SensorDeviceClass.TEMPERATURE,
    # Add other mappings as needed
}

# Units classes mapping
UNIT_MAPPINGS = {
    "wh": UnitOfEnergy.WATT_HOUR,
    "kwh": UnitOfEnergy.KILO_WATT_HOUR,
    "w": UnitOfPower.WATT,
    "m3": UnitOfVolume.CUBIC_METERS,
    "m3/h": UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
    "m3_h": UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,  # pyMeterBus name
    "c": UnitOfTemperature.CELSIUS,
    "°c": UnitOfTemperature.CELSIUS,  # "°C" after sensor.py lower()
    "k": UnitOfTemperature.KELVIN,
    "none": None,
    # Add other units as needed
}

MEDIUM_MAPPINGS = {
    0x00: "Other",
    0x01: "Oil",
    0x02: "Electricity",
    0x03: "Gas",
    0x04: "Heat",
    0x05: "Steam",
    0x06: "Hot Water",
    0x07: "Water",
    0x08: "Heat Cost Allocator",
    0x09: "Compressed Air",
    0x0A: "Cooling Load Meter (Outlet)",
    0x0B: "Cooling Load Meter (Inlet)",
    0x0C: "Heat (Inlet)",
    0x0D: "Heat / Cooling Load Meter",
    0x0E: "Bus / System",
    0x0F: "Unknown Medium",
    0x16: "Cold Water",
    0x17: "Dual Water",
    # Add other mappings as needed
}

@dataclass
class MBusRecord:
    """Class to hold MBus record data."""
    name: str
    value: float
    unit: str
    device_class: str