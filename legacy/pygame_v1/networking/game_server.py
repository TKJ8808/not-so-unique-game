# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ef17b65f9dcb8e19a8d2
"""Authoritative Game Server."""
import socket
import threading
import time
from typing import Dict
from .protocol import Protocol, MessageType

class GameServer:
    def __init__(self, host: str = '0.0.0.0', port: int = 5555, max_players: int = 5):
        self.host = host
        self.port = port
        self.max_players = max_players
        self.connected_clients: Dict[int, dict] = {}
        self.input_buffer: Dict[int, dict] = {}
        self._running = False
        self.next_player_id = 1
        
        self.tcp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.tcp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.tcp_sock.bind((self.host, self.port))
        
        self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp_sock.bind((self.host, self.port))
        self.udp_sock.setblocking(False)
        
        self.threads = []

    def start(self):
        """Start the game server."""
        self._running = True
        self.tcp_sock.listen(self.max_players)
        
        t1 = threading.Thread(target=self._tcp_listener, daemon=True)
        t2 = threading.Thread(target=self._udp_receiver, daemon=True)
        t3 = threading.Thread(target=self._game_tick, daemon=True)
        
        t1.start()
        t2.start()
        t3.start()
        
        self.threads.extend([t1, t2, t3])
        print(f"[{time.strftime('%X')}] Server started on port {self.port}")

    def stop(self):
        """Stop the game server."""
        self._running = False
        try:
            self.tcp_sock.close()
            self.udp_sock.close()
        except Exception:
            pass
        print(f"[{time.strftime('%X')}] Server stopped.")

    def _tcp_listener(self):
        while self._running:
            try:
                self.tcp_sock.settimeout(1.0)
                client_sock, addr = self.tcp_sock.accept()
                client_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                
                if len(self.connected_clients) >= self.max_players:
                    client_sock.close()
                    continue
                    
                player_id = self.next_player_id
                self.next_player_id += 1
                
                self.connected_clients[player_id] = {
                    'tcp': client_sock,
                    'udp': None,
                    'last_seen': time.time()
                }
                
                welcome_msg = Protocol.encode(MessageType.WELCOME, {'player_id': player_id})
                client_sock.sendall(welcome_msg)
                
                print(f"[{time.strftime('%X')}] Player {player_id} connected from {addr}")
            except socket.timeout:
                continue
            except Exception as e:
                if self._running:
                    print(f"TCP Listener Error: {e}")

    def _udp_receiver(self):
        while self._running:
            try:
                data, addr = self.udp_sock.recvfrom(4096)
                msg_type, payload = Protocol.decode(data)
                
                if msg_type == MessageType.INPUT:
                    player_id = payload.get('player_id')
                    if player_id in self.connected_clients:
                        self.connected_clients[player_id]['udp'] = addr
                        self.connected_clients[player_id]['last_seen'] = time.time()
                        self.input_buffer[player_id] = payload
            except BlockingIOError:
                time.sleep(0.001)
            except Exception as e:
                if self._running:
                    print(f"UDP Receiver Error: {e}")

    def _game_tick(self):
        tick_rate = 1.0 / 30.0
        while self._running:
            start_time = time.time()
            
            disconnected = []
            for pid, client in self.connected_clients.items():
                if time.time() - client['last_seen'] > 10.0:
                    disconnected.append(pid)
                    
            for pid in disconnected:
                print(f"[{time.strftime('%X')}] Player {pid} timed out.")
                try:
                    self.connected_clients[pid]['tcp'].close()
                except Exception:
                    pass
                del self.connected_clients[pid]
                if pid in self.input_buffer:
                    del self.input_buffer[pid]
                    
            state_msg = Protocol.encode_snapshot(
                players=[{'id': p, 'input': self.input_buffer.get(p)} for p in self.connected_clients],
                bots=[], bullets=[], resources=[], score=0
            )
            
            for pid, client in self.connected_clients.items():
                if client['udp']:
                    try:
                        self.udp_sock.sendto(state_msg, client['udp'])
                    except Exception:
                        pass
                        
            elapsed = time.time() - start_time
            sleep_time = tick_rate - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)
