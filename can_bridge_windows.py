import socket
import can

# Configuration
UDP_IP_LOCAL = "0.0.0.0"  # Local IP to bind to
#UDP_IP_LOCAL = "158.196.93.122"
UDP_PORT = 7777  # Port to listen on
UDP_DEST_PORT = 7777  # Destination UDP port
#UDP_DEST_IP = None

VECTOR_CAN_CHANNEL = '0'  # Adjust if needed
BITRATE = 500000  # Standard CAN bitrate
DATA_BITRATE = 2000000  # CAN FD data bitrate (2 Mbps)


def _is_vector_fd_flag_error(exception):
    error_text = str(exception).upper()
    return "XL_ERR_INVALID_FDFLAG_MODE20" in error_text or "ERROR CODE 515" in error_text

def main():
    # Setup UDP
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((UDP_IP_LOCAL, UDP_PORT))
    print(f"Listening for UDP messages on {UDP_IP_LOCAL}:{UDP_PORT}")

    # Initialize Vector CAN bus
    bus = None
    vector_fd_enabled = False
    try:
        # Try with explicit data bitrate first
        bus = can.Bus(
            interface="vector",
            channel=VECTOR_CAN_CHANNEL,
            bitrate=BITRATE,
            data_bitrate=DATA_BITRATE,
            app_name="Canoe",
            fd=True,
        )
        vector_fd_enabled = True
        print("Connected to Vector CAN with FD support.")
    except Exception as e:
        try:
            # Fallback: try without setting bitrates (use existing settings)
            print(f"FD init with explicit bitrates failed: {e}")
            print("Trying FD init using existing channel settings...")
            bus = can.Bus(interface="vector", channel=VECTOR_CAN_CHANNEL, app_name="Canoe", fd=True)
            vector_fd_enabled = True
            print("Connected to Vector CAN with FD support (existing channel settings).")
        except Exception as e2:
            try:
                print(f"FD init failed: {e2}")
                print("Falling back to classic CAN mode (fd=False)...")
                bus = can.Bus(
                    interface="vector",
                    channel=VECTOR_CAN_CHANNEL,
                    bitrate=BITRATE,
                    app_name="Canoe",
                    fd=False,
                )
                vector_fd_enabled = False
                print("Connected to Vector CAN in classic mode (FD disabled).")
            except Exception as e3:
                print(f"Error connecting to Vector CAN: {e3}")
                return
      # Create CAN listener with client tracking
    can_listener = CanToUdp(sock)
    notifier = can.Notifier(bus, [can_listener])

    while True:
        try:
            # Receive UDP message and send to CAN
            data, addr = sock.recvfrom(1024)
            
            # If UDP_DEST_IP is configured, only process messages from that IP
            configured_dest_ip = globals().get("UDP_DEST_IP")
            if configured_dest_ip and addr[0] != configured_dest_ip:
                print(f"Ignoring message from {addr[0]} (configured to accept only from {configured_dest_ip})")
                continue
            
            message_str = data.decode()
            print(f"Raw UDP message from {addr}: '{message_str}'")  # Debug output
            parts = message_str.split(',')
            print(f"Split parts: {parts}")  # Debug output

            brs_flag = '0'
            esi_flag = '0'
            
            # Update the CAN listener with the current client address
            can_listener.set_current_client(addr)
            
            # Handle various message formats
            if len(parts) == 2:
                can_id, hex_data = parts
                can_id = int(can_id)
                can_data = bytes.fromhex(hex_data)
                is_fd = len(can_data) > 8  # Auto-detect CAN FD based on data length
            elif len(parts) == 3:
                can_id, hex_data, fd_flag = parts
                can_id = int(can_id)
                can_data = bytes.fromhex(hex_data)
                is_fd = bool(int(fd_flag))  # Use explicit FD flag
            elif len(parts) >= 4:
                # Handle 5-part format: can_id, hex_data, fd_flag, BRS, ESI
                can_id = int(parts[0])
                hex_data = parts[1]
                fd_flag = parts[2] if len(parts) > 2 else '0'
                brs_flag = parts[3] if len(parts) > 3 else '0'  # Bit Rate Switch
                esi_flag = parts[4] if len(parts) > 4 else '0'  # Error State Indicator
                is_fd = bool(int(fd_flag))
                can_data = bytes.fromhex(hex_data)
            else:
                raise ValueError(f"Invalid message format: expected at least 2 parts, got {len(parts)}")

            if len(can_data) > 64:
                raise ValueError(f"CAN payload too long: {len(can_data)} bytes (max 64 for CAN FD)")
            
            # Check if CAN ID is valid and determine if extended ID is needed
            is_extended_id = can_id > 0x7FF  # Standard CAN limit is 0x7FF (2047)
            if is_extended_id and can_id > 0x1FFFFFFF:  # Extended CAN limit
                raise ValueError(f"CAN ID {can_id} (0x{can_id:X}) exceeds maximum extended CAN ID (0x1FFFFFFF)")
              # Create and send CAN message
            requested_fd = is_fd
            if requested_fd and not vector_fd_enabled:
                if len(can_data) > 8:
                    raise ValueError("Received CAN FD frame (>8 bytes) but channel is in classic CAN mode")
                print("FD requested but channel is classic CAN; sending as classic frame.")
                is_fd = False
                brs_flag = '0'
                esi_flag = '0'

            msg = can.Message(
                arbitration_id=can_id, 
                data=can_data, 
                is_extended_id=is_extended_id, 
                is_fd=is_fd,
                bitrate_switch=bool(int(brs_flag)) if is_fd else False,
                error_state_indicator=bool(int(esi_flag)) if is_fd else False
            )
            try:
                bus.send(msg)
            except Exception as send_error:
                if requested_fd and _is_vector_fd_flag_error(send_error):
                    if len(can_data) > 8:
                        raise ValueError(
                            "Vector channel rejected FD flag (error 515) and payload is >8 bytes; cannot down-convert to classic CAN"
                        ) from send_error

                    print("Vector rejected FD flag (error 515). Switching runtime mode to classic CAN and retrying frame.")
                    vector_fd_enabled = False
                    classic_msg = can.Message(
                        arbitration_id=can_id,
                        data=can_data,
                        is_extended_id=is_extended_id,
                        is_fd=False,
                        bitrate_switch=False,
                        error_state_indicator=False,
                    )
                    bus.send(classic_msg)
                    is_fd = False
                    brs_flag = '0'
                    esi_flag = '0'
                else:
                    raise

            print(
                f"Received from {addr}: CAN ID={can_id} (0x{can_id:X}), Data={hex_data}, "
                f"FD={is_fd}, BRS={bool(int(brs_flag)) if is_fd else False}, "
                f"ESI={bool(int(esi_flag)) if is_fd else False}, Extended={is_extended_id} -> Sent to Vector CAN"
            )

        except Exception as e:
            print(f"Error processing message: {e}")

class CanToUdp(can.Listener):
    """ CAN Listener to send received CAN messages to UDP """

    def __init__(self, sock):
        self.sock = sock
        self.client_addresses = set()  # Track all clients that have sent messages
        self.current_client = None     # Track the most recent client

    def set_current_client(self, addr):
        """ Set the current client address and add to tracked clients """
        self.current_client = addr
        self.client_addresses.add(addr)

    def on_message_received(self, msg):
        """ Called when a CAN message is received """
        try:
            can_id = msg.arbitration_id
            hex_data = msg.data.hex()
            is_fd = getattr(msg, 'is_fd', False)
            brs = getattr(msg, 'bitrate_switch', False)
            esi = getattr(msg, 'error_state_indicator', False)
            
            # Send 5-part format: can_id, hex_data, fd_flag, BRS, ESI
            message = f"{can_id},{hex_data},{int(is_fd)},{int(brs)},{int(esi)}"

            configured_dest_ip = globals().get("UDP_DEST_IP")
            if configured_dest_ip:
                self.sock.sendto(message.encode(), (configured_dest_ip, UDP_DEST_PORT))
                print(f"CAN Bus -> UDP: CAN ID={can_id}, Data={hex_data}, FD={is_fd}, BRS={brs}, ESI={esi} -> Sent to {configured_dest_ip}:{UDP_DEST_PORT}")
                return
            
            # Send to all known clients, or to the most recent client if available
            if self.client_addresses:
                for client_addr in self.client_addresses:
                    self.sock.sendto(message.encode(), (client_addr[0], UDP_DEST_PORT))
                    print(f"CAN Bus -> UDP: CAN ID={can_id}, Data={hex_data}, FD={is_fd}, BRS={brs}, ESI={esi} -> Sent to {client_addr[0]}:{UDP_DEST_PORT}")
            else:
                print(f"CAN Bus -> UDP: CAN ID={can_id}, Data={hex_data}, FD={is_fd}, BRS={brs}, ESI={esi} -> No clients to send to")
                
        except Exception as e:
            print(f"Error sending CAN message to UDP: {e}")

if __name__ == "__main__":
    main()
