"""
Cloudflare Access JWT verification.

Cloudflare Access sits in front of robot.example.com. Every request the Pi
receives carries a header:

    Cf-Access-Jwt-Assertion: <compact JWT>

This module verifies that JWT using the team's public JWKS. Keys are cached
in-memory for 1 h and re-fetched on failure.

Both P1 and P2 use this — P2 for /webrtc/offer, P1 for /api/ice-config and
/control/ws.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx
import jwt
from jwt import PyJWKClient

from shared.logging_setup import get_logger

log = get_logger(__name__)


class CfAccessError(Exception):
    """Raised when a Cloudflare Access JWT fails verification."""


@dataclass
class CfAccessIdentity:
    """Verified identity extracted from a Cloudflare Access JWT."""

    email: str
    user_uuid: str
    expires_at: int
    raw_claims: dict[str, Any]

    @property
    def is_expired(self) -> bool:
        return time.time() >= self.expires_at


class CfAccessVerifier:
    """
    Verifies Cloudflare Access JWTs.

    Thread-safe for concurrent verifications (PyJWKClient caches internally).
    """

    def __init__(self, team_domain: str, audience: str, *, jwks_ttl_s: int = 3600):
        self._team_domain = team_domain.rstrip("/")
        self._audience = audience
        self._jwks_url = f"https://{self._team_domain}/cdn-cgi/access/certs"
        self._jwks_client = PyJWKClient(self._jwks_url, cache_keys=True, lifespan=jwks_ttl_s)
        self._issuer = f"https://{self._team_domain}"

    def verify(self, token: str) -> CfAccessIdentity:
        if not token:
            raise CfAccessError("missing_token")

        # Strip "Bearer " prefix if present (some clients include it).
        if token.startswith("Bearer "):
            token = token[7:]

        try:
            signing_key = self._jwks_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "aud", "iss"]},
            )
        except jwt.ExpiredSignatureError as e:
            log.warning("cf_access_expired", err=str(e))
            raise CfAccessError("expired") from e
        except jwt.InvalidTokenError as e:
            log.warning("cf_access_invalid", err=str(e))
            raise CfAccessError("invalid") from e
        except httpx.HTTPError as e:
            log.error("jwks_fetch_failed", err=str(e))
            raise CfAccessError("jwks_unavailable") from e

        email = claims.get("email") or claims.get("identity_nonce", "unknown")
        return CfAccessIdentity(
            email=email,
            user_uuid=claims.get("sub", ""),
            expires_at=int(claims["exp"]),
            raw_claims=claims,
        )
