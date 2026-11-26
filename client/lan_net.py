# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a54963992496920aaf02
"""LAN multiplayer: packets, UDP endpoints and game discovery.

One PC hosts. It runs the match (sim/fighters.py) and every AI fighter, and it decides what
happened: hits, kills, pickups. Players on other PCs send their inputs 20 times a second and get
a snapshot of the match back after every simulation step. They predict their own movement
locally (the movement code is deterministic), so their own fighter reacts at once; everyone else
is drawn 100 ms in the past, between two snapshots.

Transport: UDP, one JSON message per datagram, zlib-compressed, starting with MAGIC. Lost
snapshots do not matter (the next one replaces them) and every input packet repeats the last few
inputs, so nothing needs resending. Discovery: a player looking for games sends a "probe" to the
network's broadcast addresses on DISCOVERY_PORT; every host answers with its game's details.

Nothing from a LAN match is stored or sent anywhere except between the PCs in the match.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import os
import random
import socket
import time
import zlib

PROTOCOL = 1
GAME_PORT = 47800
DISCOVERY_PORT = 47801
MAGIC = b"AAL1"
MAX_DATAGRAM = 60000
MAX_JSON = 200_000                 # decompressed size limit (no zip bombs)
MAX_FIGHTERS = 8
NAME_LEN = 16


def _netsim() -> dict | None:
    """Tests only: ADAPTIVE_ARENA_NETSIM="loss=0.05,delay=25,jitter=15" makes every packet this
    program sends get lost with that probability and arrive delay +- jitter ms late."""
    spec = os.environ.get("ADAPTIVE_ARENA_NETSIM", "")
    if not spec:
        return None
    out = {"loss": 0.0, "delay": 0.0, "jitter": 0.0}
    for part in spec.split(","):
        k, _, v = part.partition("=")
        if k.strip() in out:
            try:
                out[k.strip()] = float(v)
            except ValueError:
                pass
    return out


NETSIM = _netsim()


def encode(msg: dict) -> bytes:
    raw = json.dumps(msg, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return MAGIC + zlib.compress(raw, 1)


def decode(data: bytes) -> dict | None:
    if len(data) > MAX_DATAGRAM or not data.startswith(MAGIC):
        return None
    try:
        d = zlib.decompressobj()
        raw = d.decompress(data[len(MAGIC):], MAX_JSON)
        if d.unconsumed_tail:
            return None
        msg = json.loads(raw)
    except (zlib.error, ValueError, UnicodeDecodeError):
        return None
    return msg if isinstance(msg, dict) else None


class Endpoint:
    """A non-blocking UDP socket. bind=None leaves it unbound until the first send (an
    ephemeral port, like any client socket)."""

    def __init__(self, bind: tuple | None = None, broadcast: bool = False):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if broadcast:
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        if bind is not None:
            self.sock.bind(bind)
        self.sock.setblocking(False)
        self.bound = bind is not None
        self.sent = self.received = self.bytes_out = 0
        self._late: list = []              # NETSIM: (due, n, data, addr) waiting to be sent
        self._n = 0

    @property
    def port(self) -> int:
        return self.sock.getsockname()[1] if self.bound else 0

    def send(self, msg, addr) -> None:
        data = msg if isinstance(msg, (bytes, bytearray)) else encode(msg)
        if NETSIM is not None:
            self.sent += 1
            if random.random() < NETSIM["loss"]:
                return
            due = time.monotonic() + max(0.0, NETSIM["delay"] + random.uniform(-1, 1) * NETSIM["jitter"]) / 1000.0
            self._n += 1
            heapq.heappush(self._late, (due, self._n, data, addr))
            self._flush()
            return
        self._sendto(data, addr)

    def _sendto(self, data, addr) -> None:
        try:
            self.sock.sendto(data, addr)
            self.bound = True
            if NETSIM is None:
                self.sent += 1
            self.bytes_out += len(data)
        except OSError:                    # unreachable network, buffer full: the next packet will do
            pass

    def _flush(self) -> None:
        now = time.monotonic()
        while self._late and self._late[0][0] <= now:
            _due, _n, data, addr = heapq.heappop(self._late)
            self._sendto(data, addr)

    def recv(self, limit: int = 400) -> list[tuple[dict, tuple]]:
        out = []
        if self._late:
            self._flush()
        if not self.bound:
            return out
        for _ in range(limit):
            try:
                data, addr = self.sock.recvfrom(65535)
            except BlockingIOError:
                break
            except ConnectionResetError:   # Windows reports an earlier send's ICMP error here
                continue
            except OSError:
                break
            m = decode(data)
            if m is not None:
                self.received += 1
                out.append((m, addr))
        return out

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


# ------------------------------------------------------------------ addresses
def primary_ip() -> str:
    """This PC's address on its main network (a UDP connect sends no packet)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def local_ips() -> list[str]:
    ips = {primary_ip()}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


def broadcast_addrs() -> list[str]:
    """The all-networks broadcast plus each local /24 network's broadcast (Windows sends
    255.255.255.255 out of one interface only)."""
    out = {"255.255.255.255"}
    for ip in local_ips():
        parts = ip.split(".")
        if len(parts) == 4:
            out.add(".".join(parts[:3] + ["255"]))
    return sorted(out)


def parse_address(text: str, default_port: int = GAME_PORT) -> tuple[str, int] | None:
    """'192.168.1.20' or '192.168.1.20:47800' -> (host, port); None if it does not look valid."""
    text = (text or "").strip()
    if not text:
        return None
    host, _, port = text.partition(":")
    try:
        p = int(port) if port else default_port
        socket.inet_aton(socket.gethostbyname(host))
    except (ValueError, OSError):
        return None
    return (host, p) if 0 < p < 65536 else None


def clean_name(s: str, fallback: str = "Player") -> str:
    s = "".join(ch for ch in str(s or "") if ch.isprintable() and ch not in "\"\\<>{}")
    s = " ".join(s.split())[:NAME_LEN]
    return s or fallback


def arena_signature(arena) -> str:
    """Short hash of the generated level: host and players must build the same arena."""
    h = hashlib.sha1()
    for group in (arena.walls_3d, arena.logs_3d, arena.platforms_3d, arena.ramps_3d):
        h.update(repr([tuple(round(v, 3) if isinstance(v, float) else v for v in b) for b in group]).encode())
    return h.hexdigest()[:16]


# ------------------------------------------------------------------ discovery
class Finder:
    """Looks for LAN games: probes once a second, keeps answers seen in the last 3.5 s.
    extra: addresses probed directly as well (this PC, or hosts you typed in)."""

    def __init__(self, broadcast: bool = True, extra=("127.0.0.1",), port: int = DISCOVERY_PORT):
        self.ep = Endpoint(None, broadcast=broadcast)
        self.broadcast, self.extra, self.port = broadcast, list(extra), port
        self.games: dict = {}
        self.next_probe = 0.0

    def tick(self) -> None:
        now = time.monotonic()
        if now >= self.next_probe:
            self.next_probe = now + 1.0
            targets = (broadcast_addrs() if self.broadcast else []) + self.extra
            for a in targets:
                self.ep.send({"t": "probe", "v": PROTOCOL}, (a, self.port))
        for m, addr in self.ep.recv():
            if m.get("t") != "game" or m.get("v") != PROTOCOL:
                continue
            try:
                key = (addr[0], int(m.get("port", GAME_PORT)))
                self.games[key] = {"addr": key, "name": clean_name(m.get("name"), "LAN game"),
                                   "mode": str(m.get("mode", ""))[:12], "players": int(m.get("players", 0)),
                                   "max": int(m.get("max", MAX_FIGHTERS)), "state": str(m.get("state", ""))[:12],
                                   "seen": now}
            except (TypeError, ValueError):
                continue
        self.games = {k: g for k, g in self.games.items() if now - g["seen"] < 3.5}

    def list(self) -> list[dict]:
        return sorted(self.games.values(), key=lambda g: (g["name"].lower(), g["addr"]))

    def close(self) -> None:
        self.ep.close()


class Responder:
    """Host side of discovery: answers probes with this game's details. If the discovery port
    is taken (another host on this PC), discovery is off and players join by address."""

    def __init__(self, info_fn, bind_host: str = "0.0.0.0", port: int = DISCOVERY_PORT):
        self.info_fn = info_fn
        try:
            self.ep = Endpoint((bind_host, port))
        except OSError:
            self.ep = None

    def tick(self) -> None:
        if self.ep is None:
            return
        for m, addr in self.ep.recv(50):
            if m.get("t") == "probe":
                self.ep.send(self.info_fn(), addr)

    def close(self) -> None:
        if self.ep is not None:
            self.ep.close()
