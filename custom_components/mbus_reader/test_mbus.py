# test_mbus.py
import serial
import meterbus
import time

def send_frame_with_debug(ser: serial.Serial, data: bytes):
    """Send frame and show what's being sent."""
    print(f"Sending: {' '.join([hex(b) for b in data])}")
    ser.write(data)

def read_frame_with_debug(ser: serial.Serial, timeout: float = 0.5) -> bytes:
    """Read response with timeout and debug output."""
    start_time = time.time()
    response = bytearray()
    
    while (time.time() - start_time) < timeout:
        if ser.in_waiting:
            data = ser.read(ser.in_waiting)
            print(f"Received: {' '.join([hex(b) for b in data])}")
            response.extend(data)
            if data[-1] == 0x16:  # Stop byte
                break
        time.sleep(0.1)
    
    return bytes(response)

def test_primary_address(port: str):
    """Test communication with primary address 1."""
    try:
        print(f"\nOpening port {port}")
        ser = serial.Serial(
            port=port,
            baudrate=2400,
            parity=serial.PARITY_EVEN,
            bytesize=serial.EIGHTBITS,
            stopbits=serial.STOPBITS_ONE,
            timeout=1
        )
        print("Port opened successfully")
        
        # Clear any pending data
        ser.reset_input_buffer()
        
        # Step 1: Send SND_NKE (initialization) to address 1
        print("\nStep 1: Sending SND_NKE to address 1")
        init_frame = bytes([0x10, 0x40, 0x01, 0x41, 0x16])
        send_frame_with_debug(ser, init_frame)
        response = read_frame_with_debug(ser)
        
        if response and response[0] == 0xE5:
            print("Initialization acknowledged")
            
            # Step 2: Send REQ_UD2 (request user data) to address 1
            print("\nStep 2: Sending REQ_UD2 to address 1")
            time.sleep(0.5)
            req_frame = bytes([0x10, 0x7B, 0x01, 0x7C, 0x16])
            send_frame_with_debug(ser, req_frame)
            response = read_frame_with_debug(ser)
            
            if response:
                print(f"\nComplete response: {' '.join([hex(b) for b in response])}")
                try:
                    frame = meterbus.load(response)
                    print("\nParsed frame:")
                    print(f"Frame type: {type(frame)}")
                    if hasattr(frame, 'to_JSON'):
                        print(f"Frame data: {frame.to_JSON()}")
                    if hasattr(frame, 'records'):
                        print("\nRecords:")
                        for record in frame.records:
                            print(f"\nRecord type: {type(record)}")
                            for attr in ['value', 'unit', 'function', 'type']:
                                if hasattr(record, attr):
                                    print(f"{attr}: {getattr(record, attr)}")
                except Exception as e:
                    print(f"Error parsing frame: {e}")
            else:
                print("No response to data request")
        else:
            print("Initialization failed")
            
    except Exception as e:
        print(f"Error: {str(e)}")
        print(f"Error type: {type(e)}")
    finally:
        ser.close()
        print("\nPort closed")

if __name__ == "__main__":
    test_primary_address("/dev/ttyUSB0")