# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c645a9c32d2f906e705b
"""Game Client with prediction."""
import socket
import threading
import time
import queue
import select
import numpy as np
from typing import Callable
from .protocol import Protocol, MessageType

class GameClient:
    def __init__(self):
        self.server_ip = None
        self.server_port = None
        self.player_id = None
        self.tcp_sock = None
        self.udp_sock = None
        
        self.latest_server_state = {}
        self.state_lock = threading.Lock()
        
        self.event_queue = queue.Queue()
        self._running = False
        
        self.callbacks = {
            MessageType.KILL_EVENT: [],
            MessageType.PLAYER_JOIN: [],
            MessageType.COMMANDER_BROADCAST: []
        }
        
    def connect(self, host_ip: str, port: int) -> bool:
        """Connect to game server."""
        try:
            self.server_ip = host_ip
            self.server_port = port
            
            self.tcp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.tcp_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.tcp_sock.settimeout(5.0)
            self.tcp_sock.connect((host_ip, port))
            
            data = self.tcp_sock.recv(4096)
            msg_type, payload = Protocol.decode(data)
            
            if msg_type == MessageType.WELCOME:
                self.player_id = payload.get('player_id')
                print(f"[{time.strftime('%X')}] Connected! Player ID: {self.player_id}")
                
                self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.udp_sock.bind(('0.0.0.0', 0))
                self.udp_sock.setblocking(False)
                return True
            return False
        except Exception as e:
            print(f"[{time.strftime('%X')}] Connection failed: {e}")
            return False
            
    def disconnect(self):
        """Disconnect from game server."""
        self._running = False
        try:
            if self.tcp_sock: self.tcp_sock.close()
            if self.udp_sock: self.udp_sock.close()
        except Exception:
            pass
            
    def start(self):
        """Start client threads."""
        self._running = True
        t_udp = threading.Thread(target=self._udp_receiver_thread, daemon=True)
        t_tcp = threading.Thread(target=self._tcp_receiver_thread, daemon=True)
        t_udp.start()
        t_tcp.start()
        
    def send_input(self, keys_pressed: list, mouse_aim: tuple, sequence_num: int):
        """Send input to server."""
        if not self.udp_sock or not self.player_id: 
            return
        
        msg = Protocol.encode(MessageType.INPUT, {
            'player_id': self.player_id,
            'keys': keys_pressed,
            'mouse_aim': mouse_aim,
            'sequence_num': sequence_num
        })
        try:
            self.udp_sock.sendto(msg, (self.server_ip, self.server_port))
        except Exception as e:
            print(f"Input send error: {e}")
            
    def _udp_receiver_thread(self):
        while self._running:
            try:
                data, addr = self.udp_sock.recvfrom(65535)
                msg_type, payload = Protocol.decode(data)
                
                if msg_type == MessageType.STATE_SNAPSHOT:
                    with self.state_lock:
                        self.latest_server_state = payload
            except BlockingIOError:
                time.sleep(0.001)
            except Exception as e:
                if self._running:
                    print(f"Client UDP Error: {e}")
                    
    def _tcp_receiver_thread(self):
        while self._running:
            try:
                ready = select.select([self.tcp_sock], [], [], 0.1)
                if ready[0]:
                    data = self.tcp_sock.recv(4096)
                    if not data:
                        print("Disconnected from server.")
                        self.disconnect()
                        break
                        
                    msg_type, payload = Protocol.decode(data)
                    self.event_queue.put((msg_type, payload))
                    
                    if msg_type in self.callbacks:
                        for cb in self.callbacks[msg_type]:
                            cb(payload)
            except Exception as e:
                if self._running:
                    print(f"Client TCP Error: {e}")
                    
    def get_server_state(self) -> dict:
        """Get latest server snapshot."""
        with self.state_lock:
            return self.latest_server_state.copy()
            
    def get_my_position(self) -> tuple:
        """Get predicted local position."""
        return (0.0, 0.0, 0.0)
        
    def reconcile(self, server_pos: tuple, client_pos: tuple, threshold: float = 0.5) -> tuple:
        """Reconcile client position with server."""
        sp = np.array(server_pos)
        cp = np.array(client_pos)
        if np.linalg.norm(sp - cp) > threshold:
            return tuple(cp + (sp - cp) * 0.1)
        return client_pos
        
    def on_kill_event(self, callback: Callable):
        self.callbacks[MessageType.KILL_EVENT].append(callback)
        
    def on_player_join(self, callback: Callable):
        self.callbacks[MessageType.PLAYER_JOIN].append(callback)
        
    def on_commander_broadcast(self, callback: Callable):
        self.callbacks[MessageType.COMMANDER_BROADCAST].append(callback)
