# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c80034737ba789835688
"""Secrets, HMAC session tokens, API keys, rate limiting and request classification."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque

TOKEN_TTL_S = 30 * 24 * 3600
PROXY_HEADERS = ("cf-connecting-ip", "x-forwarded-for", "x-real-ip", "forwarded", "cf-ray")


def _read_or_create(path: str, nbytes: int = 32) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            v = fh.read().strip()
        if v:
            return v
    v = secrets.token_urlsafe(nbytes)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(v)
    return v


class Secrets:
    def __init__(self, data_dir: str):
        self.hmac_key = _read_or_create(os.path.join(data_dir, "secret.key")).encode()
        # Key for trusted clients on machines you control (desktop "desktop"/"sim" roles, mock
        # tools). Never ship it inside a public build: public players use the consent token.
        key_path = os.path.join(data_dir, "client_api_key")
        old_path = os.path.join(data_dir, "ue5_api_key")       # name before 2026-10-29
        if not os.path.exists(key_path) and os.path.exists(old_path):
            os.replace(old_path, key_path)
        self.client_api_key = _read_or_create(key_path)
        self.admin_key = _read_or_create(os.path.join(data_dir, "admin.key"))

    # ------------------------------------------------------------- tokens
    def issue_token(self, anon_id: str, now: float | None = None) -> str:
        issued = int(now if now is not None else time.time())
        msg = f"{anon_id}.{issued}".encode()
        sig = base64.urlsafe_b64encode(hmac.new(self.hmac_key, msg, hashlib.sha256).digest()).decode().rstrip("=")
        return f"{anon_id}.{issued}.{sig}"

    def verify_token(self, token: str | None, now: float | None = None) -> str | None:
        """Returns the anon_id for a valid, unexpired token, else None."""
        if not token or len(token) > 200:
            return None
        parts = token.split(".")
        if len(parts) != 3:
            return None
        anon_id, issued_s, sig = parts
        if not valid_anon_id(anon_id) or not issued_s.isdigit():
            return None
        expected = self.issue_token(anon_id, int(issued_s)).split(".")[2]
        if not hmac.compare_digest(sig, expected):
            return None
        now = now if now is not None else time.time()
        if now - int(issued_s) > TOKEN_TTL_S or int(issued_s) - now > 300:
            return None
        return anon_id

    def check_api_key(self, key: str | None) -> bool:
        return bool(key) and hmac.compare_digest(key, self.client_api_key)

    def check_admin_key(self, key: str | None) -> bool:
        return bool(key) and hmac.compare_digest(key, self.admin_key)

    def hash_ip(self, ip: str) -> str:
        return hmac.new(self.hmac_key, ip.encode(), hashlib.sha256).hexdigest()[:16]

    @staticmethod
    def hash_token(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()


def valid_anon_id(v: str) -> bool:
    try:
        return str(uuid.UUID(v, version=4)) == v
    except (ValueError, AttributeError, TypeError):
        return False


class TokenBucket:
    def __init__(self, rate: float, burst: float):
        self.rate, self.burst = rate, burst
        self.tokens = burst
        self.t = time.monotonic()

    def allow(self, cost: float = 1.0) -> bool:
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= cost:
            self.tokens -= cost
            return True
        return False


class WindowLimiter:
    """At most `limit` events per key per `window_s` seconds."""

    def __init__(self, limit: int, window_s: float):
        self.limit, self.window_s = limit, window_s
        self._hits: dict = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window_s:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


def client_ip(scope_client, headers) -> str:
    cf = headers.get("cf-connecting-ip")
    if cf:
        return cf.strip()[:64]
    return (scope_client.host if scope_client else "unknown")[:64]


def is_direct_local(scope_client, headers) -> bool:
    """True only for requests from this machine that did not pass through a proxy/tunnel.

    cloudflared connects from localhost, so a loopback address alone is not enough.
    """
    if scope_client is None or scope_client.host not in ("127.0.0.1", "::1", "localhost"):
        return False
    return not any(h in headers for h in PROXY_HEADERS)
