# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-e2ab873646ac0ccdb864
"""LAN Discovery via UDP broadcast."""
import socket
import threading
import time
import json
from dataclasses import dataclass
from typing import List

@dataclass
class GameInfo:
    host_ip: str
    host_name: str
    port: int
    current_players: int
    max_players: int

class LANDiscovery:
    DISCOVERY_PORT = 5556
    GAME_PORT = 5555
    MAGIC = b'NEURAL_WARFARE_v1'

    def __init__(self, host_name: str = "Host", max_players: int = 4):
        self.host_name = host_name
        self.max_players = max_players
        self.current_players = 0
        self._broadcasting = False
        self._broadcast_thread = None

    def start_broadcasting(self):
        """Start UDP broadcast for LAN discovery."""
        self._broadcasting = True
        self._broadcast_thread = threading.Thread(target=self._broadcast_loop, daemon=True)
        self._broadcast_thread.start()

    def stop_broadcasting(self):
        """Stop UDP broadcast."""
        self._broadcasting = False
        if self._broadcast_thread:
            self._broadcast_thread.join(timeout=1.0)

    def _broadcast_loop(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            while self._broadcasting:
                try:
                    payload = json.dumps({
                        'host_name': self.host_name,
                        'port': self.GAME_PORT,
                        'current_players': self.current_players,
                        'max_players': self.max_players
                    }).encode('utf-8')
                    packet = self.MAGIC + b'|' + payload
                    sock.sendto(packet, ('<broadcast>', self.DISCOVERY_PORT))
                except Exception as e:
                    print(f"Broadcast error: {e}")
                time.sleep(2.0)

    @staticmethod
    def discover_games(timeout: float = 5.0) -> List[GameInfo]:
        """Discover games on LAN."""
        games = []
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(('', LANDiscovery.DISCOVERY_PORT))
            sock.settimeout(timeout)
            start_time = time.time()
            
            while time.time() - start_time < timeout:
                try:
                    data, addr = sock.recvfrom(1024)
                    if LANDiscovery.MAGIC in data:
                        parts = data.split(b'|', 1)
                        if len(parts) == 2:
                            info = json.loads(parts[1].decode('utf-8'))
                            games.append(GameInfo(
                                host_ip=addr[0],
                                host_name=info['host_name'],
                                port=info['port'],
                                current_players=info['current_players'],
                                max_players=info['max_players']
                            ))
                except socket.timeout:
                    break
                except Exception as e:
                    print(f"Discovery error: {e}")
        return games
