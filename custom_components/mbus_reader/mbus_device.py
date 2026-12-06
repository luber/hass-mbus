"""MBus device handling."""
import logging
import time
from typing import Optional, Dict

import serial
import meterbus

from .const import (
    MBusRecord,
    UNIT_MAPPINGS,
    MEDIUM_MAPPINGS
)
from .mbus_helpers import (
    ping_address,
    query_mbus_data,
    query_mbus_data_secondary,
    init_slaves,
)

_LOGGER = logging.getLogger(__name__)

class MBusDevice:
    """Representation of an MBus device."""

    def __init__(
        self,
        port: str,
        baudrate: int,
        primary_address: int,
    ) -> None:
        """Initialize the MBus device."""
        self._port = port
        self._baudrate = baudrate
        self._address = primary_address
        self._manufacturer: Optional[str] = None
        self._serial_number: Optional[str] = None
        self._version: Optional[str] = None
        self._medium: Optional[str] = None
        _LOGGER.debug("Initialized MBus device with port=%s, baudrate=%d, address=%d",
                     port, baudrate, primary_address)

    def _init_connection(self) -> serial.Serial:
        """Initialize serial connection."""
        return serial.Serial(
            port=self._port,
            baudrate=self._baudrate,
            parity=serial.PARITY_EVEN,
            bytesize=serial.EIGHTBITS,
            stopbits=serial.STOPBITS_ONE,
            timeout=1
        )

    def update(self) -> Dict[str, MBusRecord]:
        """Update data from MBus device."""
        _LOGGER.debug("Starting update")
        try:
            with self._init_connection() as ser:
                # Try initialization multiple times
                for attempt in range(3):
                    _LOGGER.debug("Initialization attempt %d/3", attempt + 1)
                    
                    # Clear any pending data
                    if ser.in_waiting:
                        _LOGGER.debug("Clearing %d pending bytes", ser.in_waiting)
                        ser.reset_input_buffer()
                    
                    # Try to initialize
                    if init_slaves(ser):
                        _LOGGER.debug("Initialization successful")
                        break
                    elif attempt < 2:  # Don't wait after last attempt
                        _LOGGER.debug("Initialization failed, waiting before retry")
                        time.sleep(1)  # Wait between attempts
                else:  # No initialization succeeded
                    _LOGGER.error("Failed to initialize MBus slaves after 3 attempts")
                    return {}

                # Proceed with communication...
                if ping_address(ser, self._address):
                    _LOGGER.debug("Device responded to primary address %d", self._address)
                    frame = query_mbus_data(ser, self._address)
                else:
                    _LOGGER.debug("No response from primary address %d", self._address)
                    return {}

                if not frame:
                    _LOGGER.error("Failed to get data from MBus device")
                    return {}
                
                # Update device info if not set
                if not self._manufacturer:
                    self._update_device_info(frame)
                
                return self._parse_frame_data(frame)
                
        except serial.SerialException as e:
            _LOGGER.error("Serial communication error: %s", e)
            return {}
        except Exception as e:
            _LOGGER.error("Error updating MBus device: %s", e)
            return {}

    def _update_device_info(self, frame: meterbus.TelegramLong) -> None:
        """Update device information from frame."""
        _LOGGER.debug("Updating device info from frame")
        try:
            # Manufacturer
            self._manufacturer = frame.manufacturer if hasattr(frame, 'manufacturer') else None

            # Accessing bodyHeader
            if hasattr(frame, 'body') and hasattr(frame.body, 'bodyHeader'):
                body_header = frame.body.bodyHeader

                # Check if 'interpreted' attribute exists
                if hasattr(body_header, 'interpreted'):
                    header_data = body_header.interpreted
                    _LOGGER.debug("Header interpreted data: %s", header_data)

                    # Extract identification
                    identification = header_data.get('identification')
                    _LOGGER.debug("Raw identification: %s", identification)

                    if identification:
                        # Process identification string
                        id_bytes = [int(b.strip(), 16) for b in identification.split(',')]
                        self._serial_number = ''.join(f'{b:02X}' for b in id_bytes)
                        _LOGGER.debug("Parsed serial number: %s", self._serial_number)
                    else:
                        self._serial_number = None

                    # Extract version
                    version_hex = header_data.get('version')
                    _LOGGER.debug("Raw version: %s", version_hex)
                    if version_hex:
                        self._version = str(int(version_hex, 16))
                    else:
                        self._version = None

                    # Extract medium
                    medium_hex = header_data.get('medium')
                    _LOGGER.debug("Raw medium: %s", medium_hex)
                    if medium_hex:
                        medium_int = int(medium_hex, 16)
                        self._medium = MEDIUM_MAPPINGS.get(medium_int, f"Unknown ({medium_int})")
                    else:
                        self._medium = None
                else:
                    _LOGGER.debug("bodyHeader has no 'interpreted' attribute")
                    self._serial_number = self._version = self._medium = None
            else:
                _LOGGER.debug("Frame body or bodyHeader is missing")
                self._serial_number = self._version = self._medium = None

            _LOGGER.debug(
                "Updated device info: manufacturer=%s, serial=%s, version=%s, medium=%s",
                self._manufacturer, self._serial_number, self._version, self._medium
            )
        except Exception as e:
            _LOGGER.error("Error updating device info: %s", e)

    def _parse_frame_data(self, frame: meterbus.TelegramLong) -> Dict[str, MBusRecord]:
        """Parse frame data into records."""
        _LOGGER.debug("Parsing frame data")
        records = {}

        if not hasattr(frame, 'records'):
            _LOGGER.error("Frame has no records attribute")
            return records

        # Debug print JSON data
        _LOGGER.debug("Frame JSON: %s", frame.to_JSON())
    
        for record in frame.records:
            try:
                # Ensure DIFE is parsed
                record.dib.parse_dife()

                # Access interpreted data
                interpreted = record.interpreted
                value = interpreted.get('value')
                unit = interpreted.get('unit')
                rec_type = interpreted.get('type')
                function_type = interpreted.get('function')
                storage_number = interpreted.get('storage_number')

                # Process rec_type to get a readable label
                if rec_type.startswith("VIFUnit."):
                    rec_type = rec_type[len("VIFUnit."):].replace('_', ' ').title()
                else:
                    rec_type = rec_type.replace('_', ' ').title()

                # Process unit
                if unit:
                    unit_str = unit.lower()
                    if unit_str.startswith("measureunit."):
                        unit_str = unit_str[len("measureunit."):]
                    unit_mapped = UNIT_MAPPINGS.get(unit_str, unit_str)
                else:
                    unit_mapped = None

                _LOGGER.debug(
                    "Record attributes: value=%s, unit=%s, type=%s, function=%s, storage_number=%s",
                    value, unit_mapped, rec_type, function_type, storage_number
                )

                if value is None or rec_type is None:
                    continue

                # Create a unique record key, including storage number
                record_key = f"{rec_type.replace(' ', '_').upper()}_{storage_number}"
                name = rec_type

                records[record_key] = MBusRecord(
                    name=name,
                    value=float(value),
                    unit=unit_mapped,
                    device_class=name.lower().replace(" ", "_")
                )
                _LOGGER.debug("Created record: %s = %s %s", name, value, unit_mapped)
            except Exception as e:
                _LOGGER.error("Error parsing record: %s", e)
                continue

        _LOGGER.debug("Parsed %d records: %s", len(records), records)
        return records

    @property
    def manufacturer(self) -> Optional[str]:
        """Return the manufacturer of the device."""
        return self._manufacturer

    @property
    def serial_number(self) -> Optional[str]:
        """Return the serial number of the device."""
        return self._serial_number

    @property
    def version(self) -> Optional[str]:
        """Return the version of the device."""
        return self._version

    @property
    def medium(self) -> Optional[str]:
        """Return the medium of the device."""
        return self._medium