"""Verify Neon-issued JWTs. Never trust demo or client-supplied actor identities."""
import logging
import os
from functools import lru_cache
from urllib.parse import urlsplit

import jwt
from fastapi import Header, HTTPException

logger = logging.getLogger(__name__)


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
    issuer, audience, url = settings()
    try:
        key = jwks(url).get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256", "ES256", "EdDSA"],
                            issuer=issuer, audience=audience,
                            options={"require": ["exp", "sub", "iss", "aud"]})
        if not isinstance(claims["sub"], str) or not claims["sub"]:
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
