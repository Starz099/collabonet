"""Production-format JWT validation, no provider or database access."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import HTTPException
from core import security

BASE = "https://test.neonauth.example/neondb/auth"
ORIGIN = "https://test.neonauth.example"

@pytest.fixture
def signed(monkeypatch):
    for name in ("NEON_AUTH_ISSUER","NEON_AUTH_AUDIENCE","NEON_AUTH_JWKS_URL"):
        monkeypatch.delenv(name,raising=False)
    monkeypatch.setenv("NEON_AUTH_BASE_URL",BASE)
    key=Ed25519PrivateKey.generate()
    monkeypatch.setattr(security,"jwks",lambda url: SimpleNamespace(get_signing_key_from_jwt=lambda _:SimpleNamespace(key=key.public_key())))
    def mint(signing_key=key,**overrides):
        return jwt.encode({"sub":"user-1","iss":ORIGIN,"aud":ORIGIN,"exp":datetime.now(timezone.utc)+timedelta(minutes=5),**overrides},signing_key,algorithm="EdDSA")
    return mint

def test_neon_origin_and_jwks_defaults(signed):
    assert security.settings()==(ORIGIN,ORIGIN,BASE+"/.well-known/jwks.json")
    assert security.verify_token(signed())=="user-1"

@pytest.mark.parametrize("claims,code",[
    ({"iss":BASE},"token_issuer_mismatch"),
    ({"aud":"wrong"},"token_audience_mismatch"),
    ({"exp":datetime.now(timezone.utc)-timedelta(minutes=1)},"token_expired"),
    ({"sub":""},"token_invalid"),
])
def test_token_rejection_is_safe_and_specific(signed,claims,code,caplog):
    token=signed(**claims)
    with pytest.raises(HTTPException) as exc:
        security.verify_token(token)
    assert exc.value.status_code==401 and exc.value.detail["code"]==code
    assert token not in caplog.text and "user-1" not in caplog.text

def test_signature_is_still_required(signed):
    with pytest.raises(HTTPException) as e:
        security.verify_token(signed(signing_key=Ed25519PrivateKey.generate()))
    assert e.value.detail["code"]=="token_signature_invalid"

def test_missing_base_and_audience_fails_closed(signed,monkeypatch):
    monkeypatch.delenv("NEON_AUTH_BASE_URL")
    monkeypatch.setenv("NEON_AUTH_ISSUER",ORIGIN)
    monkeypatch.setenv("NEON_AUTH_JWKS_URL",BASE+"/.well-known/jwks.json")
    with pytest.raises(HTTPException) as e:
        security.verify_token(signed())
    assert e.value.status_code==503

def test_explicit_configuration_overrides_defaults(signed,monkeypatch):
    monkeypatch.setenv("NEON_AUTH_ISSUER",BASE)
    monkeypatch.setenv("NEON_AUTH_JWKS_URL",BASE+"/keys")
    assert security.settings()==(BASE,ORIGIN,BASE+"/keys")
