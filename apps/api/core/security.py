"""Verify Neon-issued JWTs. Never trust demo or client-supplied actor identities."""
import os
from functools import lru_cache
import jwt
from fastapi import Header, HTTPException

@lru_cache(maxsize=4)
def jwks(url):
    return jwt.PyJWKClient(url, timeout=5, cache_keys=False)

def verify_token(token: str) -> str:
    issuer = os.getenv("NEON_AUTH_ISSUER")
    audience = os.getenv("NEON_AUTH_AUDIENCE")
    url = os.getenv("NEON_AUTH_JWKS_URL")
    if not all((issuer, audience, url)) or not url.startswith("https://"):
        raise HTTPException(503, "API authentication is not configured: set NEON_AUTH_ISSUER, NEON_AUTH_AUDIENCE and NEON_AUTH_JWKS_URL on the backend.")
    try:
        key = jwks(url).get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256", "ES256", "EdDSA"],
                            issuer=issuer, audience=audience,
                            options={"require": ["exp", "sub", "iss", "aud"]})
        if not isinstance(claims["sub"], str) or not claims["sub"]:
            raise ValueError("invalid subject")
        return claims["sub"]
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "Authentication provider is temporarily unavailable") from None
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(401, "Invalid or expired session") from None

def subject(authorization: str = Header(default="")) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Sign in required")
    return verify_token(token)
