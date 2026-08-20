"""Supabase bearer-token validation and authenticated request identity."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWTError

from job_assistant.config import Settings, get_settings


bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    user_id: UUID
    claims: dict[str, Any]


class JwtValidator:
    """Validate asymmetric Supabase access tokens through project JWKS."""

    def __init__(
        self,
        settings: Settings,
        *,
        jwk_client: PyJWKClient | None = None,
    ) -> None:
        issuer = settings.jwt_issuer
        jwks_url = settings.jwks_url
        if not issuer or not jwks_url:
            raise ValueError("Supabase JWT issuer and JWKS URL are not configured")
        self.issuer = issuer
        self.audience = settings.supabase_jwt_audience
        self.clock_skew_seconds = settings.jwt_clock_skew_seconds
        self.jwk_client = jwk_client or PyJWKClient(
            jwks_url,
            cache_keys=True,
            max_cached_keys=16,
            cache_jwk_set=True,
            lifespan=600,
        )

    def validate(self, token: str) -> AuthenticatedUser:
        try:
            header = jwt.get_unverified_header(token)
            algorithm = header.get("alg")
            if algorithm not in {"RS256", "ES256"}:
                raise jwt.InvalidAlgorithmError(
                    "Only asymmetric Supabase signing keys are accepted"
                )
            if not header.get("kid"):
                raise jwt.InvalidTokenError("Token key ID is missing")
            signing_key = self.jwk_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=[algorithm],
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.clock_skew_seconds,
                options={"require": ["sub", "iss", "aud", "exp"]},
            )
            user_id = UUID(str(claims["sub"]))
        except (PyJWTError, KeyError, TypeError, ValueError) as exc:
            raise _invalid_credentials() from exc
        return AuthenticatedUser(user_id=user_id, claims=dict(claims))


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="The access token is invalid or expired",
        headers={"WWW-Authenticate": "Bearer"},
    )


@lru_cache
def get_jwt_validator() -> JwtValidator:
    try:
        return JwtValidator(get_settings())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication is not configured",
        ) from exc


def get_authenticated_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    validator: Annotated[JwtValidator, Depends(get_jwt_validator)],
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise _invalid_credentials()
    return validator.validate(credentials.credentials)


AuthenticatedUserDependency = Annotated[
    AuthenticatedUser,
    Depends(get_authenticated_user),
]
