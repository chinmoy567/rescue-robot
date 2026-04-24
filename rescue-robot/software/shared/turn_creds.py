"""
Time-based TURN credentials (RFC 7635 / "TURN REST API").

Both P1 (issues to the browser via /api/ice-config) and P2 (uses for its own
aiortc peer connection) derive the same credentials from the same static
secret. The secret lives in .env as TURN_STATIC_AUTH_SECRET.

This matches how coturn's `use-auth-secret` and Metered.ca's REST pattern
work.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import time
from dataclasses import dataclass


@dataclass
class TurnCredential:
    username: str
    password: str
    expires_at: int     # unix seconds


def make_turn_credential(
    user_id: str,
    secret: str,
    ttl_seconds: int = 28800,   # 8 h, matches CF Access session
    *,
    now: int | None = None,
) -> TurnCredential:
    """
    Build a time-based credential pair.

    The username format is "<expires>:<user_id>". The password is
    base64( HMAC-SHA1(secret, username) ).

    coturn config must match:
        use-auth-secret
        static-auth-secret=<same value>
    """
    if now is None:
        now = int(time.time())
    expires = now + ttl_seconds
    username = f"{expires}:{user_id}"
    digest = hmac.new(
        secret.encode("utf-8"),
        username.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    password = base64.b64encode(digest).decode("ascii")
    return TurnCredential(username=username, password=password, expires_at=expires)
