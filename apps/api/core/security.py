"""Verify API JWTs. Never trust client-supplied actor identities.

Neon Auth tokens are the normal path. For local development only, DEMO_AUTH=true lets the API sign
short-lived HS256 tokens for seeded demo users (subjects starting with "demo:"). Demo tokens are
rejected whenever DEMO_AUTH is off or APP_ENV=production, so they can never reach a deployed API.
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from urllib.parse import urlsplit

import jwt
from fastapi import Header, HTTPException

logger = logging.getLogger(__name__)
DEMO_ISSUER = "collabonet-demo"
DEMO_PREFIX = "demo:"
DEMO_TOKEN_MINUTES = 60


def demo_enabled() -> bool:
    return (os.getenv("DEMO_AUTH", "").strip().lower() == "true"
            and os.getenv("APP_ENV", "").strip().lower() != "production")


def demo_secret() -> str:
    secret = os.getenv("DEMO_AUTH_SECRET", "")
    if len(secret) < 32:
        raise auth_failure(503, "auth_configuration", "DEMO_AUTH_SECRET must be set to at least 32 characters.")
    return secret


def issue_demo_token(sub: str) -> tuple[str, datetime]:
    if not demo_enabled():
        raise auth_failure(404, "demo_disabled", "Demo sign-in is not enabled.")
    if not sub.startswith(DEMO_PREFIX):
        raise ValueError("demo subjects must use the demo prefix")
    expires = datetime.now(timezone.utc) + timedelta(minutes=DEMO_TOKEN_MINUTES)
    token = jwt.encode({"sub": sub, "iss": DEMO_ISSUER, "aud": DEMO_ISSUER, "exp": expires,
                        "iat": datetime.now(timezone.utc)}, demo_secret(), algorithm="HS256")
    return token, expires


def verify_demo_token(token: str) -> str:
    try:
        claims = jwt.decode(token, demo_secret(), algorithms=["HS256"], issuer=DEMO_ISSUER, audience=DEMO_ISSUER,
                            options={"require": ["exp", "sub", "iss", "aud"]})
    except jwt.ExpiredSignatureError:
        raise auth_failure(401, "token_expired", "API token expired. Retry account access.") from None
    except jwt.PyJWTError:
        raise auth_failure(401, "token_invalid", "Invalid API token.") from None
    sub = claims["sub"]
    if not isinstance(sub, str) or not sub.startswith(DEMO_PREFIX) or len(sub) <= len(DEMO_PREFIX):
        raise auth_failure(401, "token_invalid", "Invalid API token.")
    return sub


def is_demo_token(token: str) -> bool:
    try:
        return jwt.decode(token, options={"verify_signature": False}).get("iss") == DEMO_ISSUER
    except jwt.PyJWTError:
        return False


@lru_cache(maxsize=4)
def jwks(url):
    return jwt.PyJWKClient(url, timeout=5, cache_keys=False)


def auth_failure(status, code, message):
    # Stable, non-sensitive codes only. Never log tokens, claim values, user
    # information, exception messages or untrusted header content.
    logger.warning("Authentication rejected: %s", code)
    return HTTPException(status, {"code": code, "message": message},
                         headers={"WWW-Authenticate": "Bearer"} if status == 401 else None)


def settings():
    # Managed Neon uses the auth URL's origin for issuer and audience, not
    # its /neondb/auth path. Explicit values allow custom trusted providers.
    base = os.getenv("NEON_AUTH_BASE_URL", "").strip().rstrip("/")
    origin = ""
    if base:
        try:
            parsed = urlsplit(base)
        except ValueError:
            raise auth_failure(503, "auth_configuration", "Invalid backend Neon Auth base URL.") from None
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise auth_failure(503, "auth_configuration", "Invalid backend Neon Auth base URL.")
        origin = f"{parsed.scheme}://{parsed.netloc}"
    issuer = os.getenv("NEON_AUTH_ISSUER", "").strip() or origin
    audience = os.getenv("NEON_AUTH_AUDIENCE", "").strip() or origin
    url = os.getenv("NEON_AUTH_JWKS_URL", "").strip() or (base + "/.well-known/jwks.json" if base else "")
    if not all((issuer, audience, url)) or not url.startswith("https://"):
        raise auth_failure(503, "auth_configuration", "API authentication is not configured: set a trusted issuer, audience and HTTPS JWKS URL.")
    return issuer, audience, url


def verify_token(token: str) -> str:
    # The unverified issuer only selects the verifier. Demo tokens are then fully verified with
    # HS256 and the local secret, and Neon tokens only ever accept asymmetric algorithms.
    if demo_enabled() and is_demo_token(token):
        return verify_demo_token(token)
    issuer, audience, url = settings()
    try:
        key = jwks(url).get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256", "ES256", "EdDSA"],
                            issuer=issuer, audience=audience,
                            options={"require": ["exp", "sub", "iss", "aud"]})
        if not isinstance(claims["sub"], str) or not claims["sub"] or claims["sub"].startswith(DEMO_PREFIX):
            raise ValueError("invalid subject")
        return claims["sub"]
    except jwt.PyJWKClientConnectionError:
        raise auth_failure(503, "auth_provider_unavailable", "Authentication provider is temporarily unavailable.") from None
    except jwt.ExpiredSignatureError:
        raise auth_failure(401, "token_expired", "API token expired. Retry account access.") from None
    except jwt.InvalidIssuerError:
        raise auth_failure(401, "token_issuer_mismatch", "API token issuer does not match the backend configuration.") from None
    except jwt.InvalidAudienceError:
        raise auth_failure(401, "token_audience_mismatch", "API token audience does not match the backend configuration.") from None
    except jwt.InvalidSignatureError:
        raise auth_failure(401, "token_signature_invalid", "API token signature could not be verified.") from None
    except jwt.PyJWKClientError:
        raise auth_failure(401, "token_key_unavailable", "API token signing key could not be found.") from None
    except (jwt.PyJWTError, ValueError, TypeError):
        raise auth_failure(401, "token_invalid", "Invalid API token.") from None


def subject(authorization: str = Header(default="")) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise auth_failure(401, "token_missing", "API token required.")
    return verify_token(token)
