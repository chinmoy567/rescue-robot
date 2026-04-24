"""
/api/ice-config — issue short-lived TURN credentials to the browser.

Flow:
  1. Request arrives. cloudflared has already authenticated via Cf Access;
     the operator identity is in the Cf-Access-Jwt-Assertion header.
  2. We rate-limit to 5 req/min/operator (prevents credential farming).
  3. We derive a time-based (HMAC-SHA1) credential pair from the shared
     static secret. Same secret is configured in coturn via
     `use-auth-secret` + `static-auth-secret`.
  4. We return primary + backup ICE servers with the same credential.
     Browser tries them in order; WebRTC ICE falls back automatically.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status

from p1_control_server.config import Settings
from p1_control_server.rate_limiter import PerKeyRateLimiter, RateLimitExceeded
from shared.cf_access import CfAccessError, CfAccessVerifier
from shared.logging_setup import get_logger
from shared.turn_creds import make_turn_credential

log = get_logger(__name__)


def build_router(
    *,
    settings: Settings,
    verifier: CfAccessVerifier,
    limiter: PerKeyRateLimiter,
) -> APIRouter:
    router = APIRouter()

    @router.get("/api/ice-config")
    async def ice_config(request: Request, response: Response) -> dict:
        token = request.headers.get("cf-access-jwt-assertion", "")
        client_host = request.client.host if request.client else ""

        if not token:
            # Dev bypass for direct-to-localhost testing
            if client_host in ("127.0.0.1", "::1"):
                operator_id = "local-dev"
            else:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="cloudflare_access_required",
                )
        else:
            try:
                identity = verifier.verify(token)
                operator_id = identity.email
            except CfAccessError as e:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"jwt_invalid: {e}",
                ) from e

        try:
            limiter.check(operator_id)
        except RateLimitExceeded as e:
            log.warning("ice_config_rate_limited", operator=operator_id)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=str(e),
            ) from e

        cred = make_turn_credential(
            user_id=operator_id,
            secret=settings.turn_static_auth_secret,
            ttl_seconds=settings.turn_ttl_seconds,
        )

        primary_urls = [u.strip() for u in settings.turn_primary_urls.split(",") if u.strip()]
        backup_urls = [u.strip() for u in settings.turn_backup_urls.split(",") if u.strip()]

        ice_servers = [
            {
                "urls": primary_urls,
                "username": cred.username,
                "credential": cred.password,
            }
        ]
        if backup_urls:
            ice_servers.append({
                "urls": backup_urls,
                "username": cred.username,
                "credential": cred.password,
            })

        # Short cache-control: browser may reload SessionGate during a session,
        # but creds are individually valid for 8 h anyway.
        response.headers["Cache-Control"] = "private, no-store"

        log.info("ice_config_issued", operator=operator_id, expires_at=cred.expires_at)
        return {
            "ice_servers": ice_servers,
            "ice_transport_policy": "relay",
            "expires_at": cred.expires_at,
        }

    return router
