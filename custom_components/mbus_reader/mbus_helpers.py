"""Helper functions for MBus communication."""
import logging
import serial
import time
from typing import Optional, List, Tuple

import meterbus
from meterbus import TelegramLong

_LOGGER = logging.getLogger(__name__)

def send_ping_frame(ser: serial.Serial, address) -> bytes:
    """Send ping frame and return the frame bytes."""
    checksum = (0x40 + address) & 0xFF  # Ensure checksum is within 0-255
    frame = bytearray([
        0x10,       # Start
        0x40,       # Control
        address,    # Address
        checksum,   # Control + Address (CS)
        0x16        # Stop
    ])
    _LOGGER.debug("Sending ping frame: %s", ' '.join([hex(b) for b in frame]))
    ser.write(frame)
    return frame

def ping_address(ser: serial.Serial, address, retries=5) -> bool:
    """Try to ping address."""
    _LOGGER.debug("Pinging address %s (retries=%d)", hex(address), retries)
    for attempt in range(retries + 1):
        _LOGGER.debug("Ping attempt %d/%d", attempt + 1, retries + 1)
        try:
            # Clear any pending data
            if ser.in_waiting:
                _LOGGER.debug("Clearing %d pending bytes", ser.in_waiting)
                ser.reset_input_buffer()

            # Send ping using our own function
            send_ping_frame(ser, address)
            
            # Wait for response
            time.sleep(0.1)
            
            # Try to read response
            if ser.in_waiting:
                response = ser.read(ser.in_waiting)
                _LOGGER.debug("Received raw response: %s", ' '.join([hex(b) for b in response]))
                
                # Check for ACK (0xE5)
                if response and response[0] == 0xE5:
                    _LOGGER.debug("Received ACK response")
                    return True
                    
                _LOGGER.debug("Received non-ACK response")
            else:
                _LOGGER.debug("No response received")
                
        except Exception as e:
            _LOGGER.debug("Error during ping: %s", e)
            
        time.sleep(0.2)  # Wait between retries

    _LOGGER.debug("All ping attempts failed")
    return False

def init_slaves(ser: serial.Serial, read_echo=False) -> bool:
    """Initialize slaves on the bus."""
    _LOGGER.debug("Starting slave initialization")
    
    # Try network layer address first (0xFE)
    _LOGGER.debug("Trying network layer address (0xFE)")
    if ping_address(ser, 0xFE):
        _LOGGER.debug("Successfully initialized with network layer address")
        return True
        
    # Try broadcast address (0xFF)
    _LOGGER.debug("Trying broadcast address (0xFF)")
    if ping_address(ser, 0xFF):
        _LOGGER.debug("Successfully initialized with broadcast address")
        return True
        
    _LOGGER.debug("Failed to initialize with both addresses")
    return False

def send_request_frame(ser: serial.Serial, address) -> bytes:
    """Send request frame and return the frame bytes."""
    checksum = (0x5B + address) & 0xFF  # REQ_UD2 Control Field is 0x5B
    frame = bytearray([
        0x10,       # Start
        0x5B,       # Control (REQ_UD2)
        address,    # Address
        checksum,   # Control + Address (CS)
        0x16        # Stop
    ])
    _LOGGER.debug("Sending request frame: %s", ' '.join([hex(b) for b in frame]))
    ser.write(frame)
    return frame

def read_response(ser: serial.Serial, timeout: float = 2.0) -> Optional[bytes]:
    """Read response based on length field."""
    response = bytearray()
    start_time = time.time()

    # Read until we get the start byte (0x68)
    while (time.time() - start_time) < timeout:
        if ser.in_waiting:
            byte = ser.read(1)
            if byte[0] == 0x68:
                response.extend(byte)
                break
        time.sleep(0.01)
    else:
        _LOGGER.debug("Timeout waiting for start byte")
        return None

    # Read next two length bytes and the second start byte
    remaining_bytes = ser.read(3)
    response.extend(remaining_bytes)

    if len(remaining_bytes) < 3:
        _LOGGER.debug("Incomplete header received")
        return None

    length1 = remaining_bytes[0]
    length2 = remaining_bytes[1]
    if length1 != length2:
        _LOGGER.debug("Length bytes do not match: %d != %d", length1, length2)
        return None

    length = length1
    _LOGGER.debug("Frame length: %d", length)

    # Read the rest of the frame (length + 3 bytes)
    # The +3 accounts for Control, Address, and Checksum + Stop bytes
    expected_length = length + 2  # Control, Address, ... , Checksum, Stop
    frame_bytes = ser.read(expected_length)
    response.extend(frame_bytes)

    if len(frame_bytes) < expected_length:
        _LOGGER.debug("Incomplete frame received")
        return None

    _LOGGER.debug("Read response: %s", ' '.join([hex(b) for b in response]))

    return bytes(response)

def query_mbus_data(ser: serial.Serial, address: int) -> Optional[TelegramLong]:
    """Query data using primary addressing."""
    _LOGGER.debug("Querying data from address %d", address)
    try:
        # Send request frame
        send_request_frame(ser, address)
        
        # Read response
        response = read_response(ser)
        
        if response:
            try:
                frame = meterbus.load(response)
                if isinstance(frame, meterbus.TelegramLong):
                    _LOGGER.debug("Successfully received long telegram")
                    return frame
                else:
                    _LOGGER.debug("Received unexpected frame type: %s", type(frame))
            except Exception as e:
                _LOGGER.debug("Error parsing response: %s", e)
        
        return None
            
    except Exception as e:
        _LOGGER.debug("Error querying data: %s", e)
        return None

def query_mbus_data_secondary(ser: serial.Serial, address: str) -> Optional[TelegramLong]:
    """Query data using secondary addressing."""
    if ping_address(ser, meterbus.ADDRESS_NETWORK_LAYER):
        meterbus.send_select_frame(ser, address)
        try:
            frame = meterbus.load(meterbus.recv_frame(ser, 1))
        except meterbus.MBusFrameDecodeError as e:
            frame = e.value

        # Ensure that the select frame request was handled by the slave
        assert isinstance(frame, meterbus.TelegramACK)

        frame = None

        meterbus.send_request_frame(
            ser, meterbus.ADDRESS_NETWORK_LAYER, read_echo=False)

        time.sleep(0.3)

        frame = meterbus.load(
            meterbus.recv_frame(ser, meterbus.FRAME_DATA_LENGTH))
        assert isinstance(frame, meterbus.TelegramLong)

        return frame
    else:
        _LOGGER.debug("No reply to network layer ping")
    
    return None