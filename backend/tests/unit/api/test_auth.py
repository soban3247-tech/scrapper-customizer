from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from job_assistant.api.auth import JwtValidator, get_authenticated_user
from job_assistant.config import Settings


ISSUER = "https://synthetic-project.supabase.test/auth/v1"
AUDIENCE = "authenticated"
USER_ID = UUID("11111111-1111-4111-8111-111111111111")


class SyntheticJwkClient:
    def __init__(self, keys: dict[str, object]) -> None:
        self.keys = keys
        self.requested_kids: list[str] = []

    def get_signing_key_from_jwt(self, token: str):
        kid = jwt.get_unverified_header(token)["kid"]
        self.requested_kids.append(kid)
        return SimpleNamespace(key=self.keys[kid])


@pytest.fixture
def signing_keys():
    first = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    second = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return first, second


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        supabase_jwt_issuer=ISSUER,
        supabase_jwks_url=f"{ISSUER}/.well-known/jwks.json",
        supabase_jwt_audience=AUDIENCE,
        jwt_clock_skew_seconds=0,
    )


def _token(private_key, *, kid: str = "key-1", **overrides) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(USER_ID),
        "iss": ISSUER,
        "aud": AUDIENCE,
        "exp": now + timedelta(minutes=5),
        "nbf": now - timedelta(seconds=1),
        **overrides,
    }
    return jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"kid": kid},
    )


def test_validates_asymmetric_token_and_rotated_key(signing_keys) -> None:
    first, second = signing_keys
    jwks = SyntheticJwkClient(
        {"key-1": first.public_key(), "key-2": second.public_key()}
    )
    validator = JwtValidator(_settings(), jwk_client=jwks)  # type: ignore[arg-type]

    assert validator.validate(_token(first)).user_id == USER_ID
    assert validator.validate(_token(second, kid="key-2")).user_id == USER_ID
    assert jwks.requested_kids == ["key-1", "key-2"]


@pytest.mark.parametrize(
    "claim_overrides",
    [
        {"aud": "wrong-audience"},
        {"iss": "https://wrong.example/auth/v1"},
        {"exp": datetime.now(UTC) - timedelta(seconds=1)},
        {"nbf": datetime.now(UTC) + timedelta(minutes=5)},
        {"sub": "not-a-uuid"},
    ],
)
def test_rejects_invalid_registered_claims(signing_keys, claim_overrides) -> None:
    private_key, _ = signing_keys
    validator = JwtValidator(
        _settings(),
        jwk_client=SyntheticJwkClient({"key-1": private_key.public_key()}),  # type: ignore[arg-type]
    )

    with pytest.raises(HTTPException) as exc_info:
        validator.validate(_token(private_key, **claim_overrides))

    assert exc_info.value.status_code == 401
    assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}


def test_rejects_symmetric_tokens_and_missing_key_id() -> None:
    validator = JwtValidator(
        _settings(),
        jwk_client=SyntheticJwkClient({}),  # type: ignore[arg-type]
    )
    now = datetime.now(UTC)
    claims = {
        "sub": str(USER_ID),
        "iss": ISSUER,
        "aud": AUDIENCE,
        "exp": now + timedelta(minutes=5),
    }
    symmetric = jwt.encode(claims, "synthetic-secret-at-least-32-bytes", algorithm="HS256")

    with pytest.raises(HTTPException) as symmetric_error:
        validator.validate(symmetric)
    assert symmetric_error.value.status_code == 401

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    missing_kid = jwt.encode(claims, private_key, algorithm="RS256")
    with pytest.raises(HTTPException) as kid_error:
        validator.validate(missing_kid)
    assert kid_error.value.status_code == 401


def test_missing_bearer_credentials_returns_401_before_configuration() -> None:
    with pytest.raises(HTTPException) as exc_info:
        get_authenticated_user(None)

    assert exc_info.value.status_code == 401
    assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}
