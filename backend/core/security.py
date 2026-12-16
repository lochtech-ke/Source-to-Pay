from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import secrets
import uuid
from typing import Any, Protocol

import bcrypt
import jwt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from backend.core.config import get_settings


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def canonical_json(data: Any) -> bytes:
    return json.dumps(data, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")


def sha256_hex(data: Any) -> str:
    return hashlib.sha256(canonical_json(data)).hexdigest()


def hmac_sha256_hex(key: str | bytes, data: Any) -> str:
    raw_key = key.encode("utf-8") if isinstance(key, str) else key
    return hmac.new(raw_key, canonical_json(data), hashlib.sha256).hexdigest()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def hash_agent_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def verify_agent_secret(secret: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_agent_secret(secret), expected_hash)


def compute_attestation_hash(agent_code: str, classification: str, runtime_version: str = "1.0") -> str:
    return sha256_hex(
        {"agent_code": agent_code, "classification": classification, "runtime_version": runtime_version}
    )[:32]


def _fernet_from_secret(secret: str) -> Fernet:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_sensitive_json(payload: dict[str, Any]) -> str:
    f = _fernet_from_secret(get_settings().beneficiary_encryption_key)
    return f.encrypt(canonical_json(payload)).decode("utf-8")


def decrypt_sensitive_json(token: str) -> dict[str, Any]:
    f = _fernet_from_secret(get_settings().beneficiary_encryption_key)
    return json.loads(f.decrypt(token.encode("utf-8")).decode("utf-8"))


def create_user_access_token(
    *,
    user_id: uuid.UUID,
    organisation_id: uuid.UUID,
    email: str,
    roles: list[str],
    ttl_minutes: int | None = None,
) -> str:
    settings = get_settings()
    now = utcnow()
    ttl = ttl_minutes or settings.jwt_access_ttl_minutes
    payload = {
        "iss": "procura-idp",
        "aud": "procura-api",
        "sub": str(user_id),
        "org_id": str(organisation_id),
        "actor_type": "human",
        "email": email,
        "roles": roles,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + dt.timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_agent_access_token(
    *,
    agent_id: uuid.UUID,
    organisation_id: uuid.UUID,
    key_id: int,
    attestation_hash: str,
    scopes: list[str],
    ttl_seconds: int | None = None,
) -> str:
    settings = get_settings()
    now = utcnow()
    ttl = ttl_seconds or settings.agent_token_ttl_seconds
    payload = {
        "iss": "procura-idp",
        "aud": "procura-control-plane",
        "sub": str(agent_id),
        "org_id": str(organisation_id),
        "actor_type": "agent",
        "kid": key_id,
        "att": attestation_hash,
        "scopes": sorted(scopes),
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + dt.timedelta(seconds=ttl)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, expected_audience: str | None = None) -> dict[str, Any]:
    settings = get_settings()
    options = {"verify_aud": expected_audience is not None}
    return jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        audience=expected_audience,
        options=options,
    )


class SignerProvider(Protocol):
    """KMS/HSM-compatible signing abstraction. Private keys must never enter LLM prompts."""

    def generate_keypair_pem(self) -> tuple[str, str]: ...
    def sign_canonical(self, private_key_pem: str, payload: dict[str, Any]) -> str: ...
    def verify_canonical(self, public_key_pem: str, payload: dict[str, Any], signature_b64: str) -> bool: ...


class LocalEd25519KMSSigner:
    """Development/local Ed25519 signer standing in for Cloud KMS / HSM asymmetric signing."""

    def generate_keypair_pem(self) -> tuple[str, str]:
        priv = Ed25519PrivateKey.generate()
        pub = priv.public_key()
        priv_pem = priv.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("utf-8")
        pub_pem = pub.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("utf-8")
        return priv_pem, pub_pem

    def sign_canonical(self, private_key_pem: str, payload: dict[str, Any]) -> str:
        priv = serialization.load_pem_private_key(private_key_pem.encode("utf-8"), password=None)
        assert isinstance(priv, Ed25519PrivateKey)
        sig = priv.sign(canonical_json(payload))
        return base64.urlsafe_b64encode(sig).decode("ascii")

    def verify_canonical(self, public_key_pem: str, payload: dict[str, Any], signature_b64: str) -> bool:
        try:
            pub = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
            assert isinstance(pub, Ed25519PublicKey)
            sig = base64.urlsafe_b64decode(signature_b64.encode("ascii"))
            pub.verify(sig, canonical_json(payload))
            return True
        except Exception:
            return False


def get_signer() -> SignerProvider:
    return LocalEd25519KMSSigner()


def generate_raw_secret() -> str:
    return f"prc_{secrets.token_urlsafe(32)}"
