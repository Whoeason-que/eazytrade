import socket
import struct
import pickle
import threading
from typing import Tuple, Any
from loguru import logger
from eazytrade.qmt import QMTMasterAccount

class QMTRequestHandler:
    def __init__(self, qmt_account: QMTMasterAccount):
        self.qmt = qmt_account

    def handle_request(self, command: str, payload: Any) -> Tuple[str, Any]:
        try:
            if command == "ping":
                return "pong", None
            elif command == "send_order":
                self.qmt.send_order(**payload)
                return "ok", None
            elif command == "get_pending_orders":
                orders = self.qmt.get_pending_orders()
                return "ok", orders
            elif command == "get_positions":
                positions = self.qmt.get_positions()
                return "ok", positions
            elif command == "get_prices":
                prices = self.qmt.get_prices()
                return "ok", prices
            else:
                return "error", f"Unknown command: {command}"
        except Exception as e:
            logger.exception("Error handling request")
            return "error", str(e)


def handle_client(conn: socket.socket, addr: tuple, request_handler: QMTRequestHandler):
    logger.info(f"Client connected: {addr}")
    try:
        while True:
            # Read length
            length_bytes = conn.recv(4)
            if not length_bytes:
                break
            if len(length_bytes) < 4:
                break
            
            msg_length = struct.unpack(">I", length_bytes)[0]
            
            # Read payload
            data = b""
            while len(data) < msg_length:
                packet = conn.recv(msg_length - len(data))
                if not packet:
                    break
                data += packet
            
            if len(data) < msg_length:
                break
                
            command, payload = pickle.loads(data)
            logger.debug(f"Received from {addr}: {command}")
            
            # Process
            status, response_payload = request_handler.handle_request(command, payload)
            
            # Send response
            resp_data = pickle.dumps((status, response_payload), protocol=4)
            resp_len = struct.pack(">I", len(resp_data))
            conn.sendall(resp_len + resp_data)
            
    except ConnectionResetError:
        pass
    except Exception as e:
        logger.error(f"Client connection error {addr}: {e}")
    finally:
        logger.info(f"Client disconnected: {addr}")
        conn.close()


def run_server(host: str = "127.0.0.1", port: int = 8888, qmt_userdata_path: str = "", account_id: str = ""):
    logger.info("Initializing QMTMasterAccount...")
    qmt_account = QMTMasterAccount(userdata_path=qmt_userdata_path, account_id=account_id)
    handler = QMTRequestHandler(qmt_account)
    
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    server.bind((host, port))
    server.listen(5)
    logger.info(f"QMT Service listening on {host}:{port}")
    
    try:
        while True:
            conn, addr = server.accept()
            # Start a thread per client
            client_thread = threading.Thread(
                target=handle_client, 
                args=(conn, addr, handler),
                daemon=True
            )
            client_thread.start()
    except KeyboardInterrupt:
        logger.info("Shutting down QMT Service.")
    finally:
        server.close()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Start QMT Backend Service")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host to bind")
    parser.add_argument("--port", type=int, default=8888, help="Port to bind")
    parser.add_argument("--userdata", type=str, required=True, help="Path to QMT userdata")
    parser.add_argument("--account", type=str, required=True, help="QMT Account ID")
    
    args = parser.parse_args()
    
    run_server(host=args.host, port=args.port, qmt_userdata_path=args.userdata, account_id=args.account)
