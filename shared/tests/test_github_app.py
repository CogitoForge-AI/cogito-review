from __future__ import annotations

import base64
from datetime import UTC, datetime

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from coreview_shared.git.github_app import (
    create_app_jwt,
    create_installation_access_token,
    get_installation,
    list_installation_repositories,
    normalize_private_key,
)


@pytest.fixture
def rsa_key_pair() -> tuple[str, str]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    public_pem = (
        private_key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    return private_pem, public_pem


def test_normalize_private_key_inline_pem(rsa_key_pair: tuple[str, str]) -> None:
    private_pem, _ = rsa_key_pair
    escaped = private_pem.replace("\n", "\\n")
    assert normalize_private_key(escaped) == private_pem


def test_normalize_private_key_base64(rsa_key_pair: tuple[str, str]) -> None:
    private_pem, _ = rsa_key_pair
    encoded = base64.b64encode(private_pem.encode("utf-8")).decode("ascii")
    assert normalize_private_key(encoded) == private_pem


def test_create_app_jwt_claims(rsa_key_pair: tuple[str, str]) -> None:
    private_pem, public_pem = rsa_key_pair
    token = create_app_jwt("12345", private_pem)
    decoded = jwt.decode(
        token,
        public_pem,
        algorithms=["RS256"],
        options={"verify_exp": False},
    )
    assert decoded["iss"] == "12345"
    assert decoded["exp"] > decoded["iat"]


@pytest.mark.asyncio
async def test_create_installation_access_token(
    rsa_key_pair: tuple[str, str],
) -> None:
    private_pem, _ = rsa_key_pair

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/app/installations/42/access_tokens")
        auth = request.headers.get("Authorization", "")
        assert auth.startswith("Bearer ")
        return httpx.Response(
            201,
            json={
                "token": "ghs_installation_token",
                "expires_at": "2030-01-01T00:00:00Z",
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        result = await create_installation_access_token(
            "12345",
            private_pem,
            42,
            client=client,
        )
    assert result.token == "ghs_installation_token"
    assert result.expires_at == datetime(2030, 1, 1, tzinfo=UTC)


@pytest.mark.asyncio
async def test_get_installation(rsa_key_pair: tuple[str, str]) -> None:
    private_pem, _ = rsa_key_pair

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/app/installations/99")
        return httpx.Response(
            200,
            json={
                "id": 99,
                "account": {"login": "acme-corp", "id": 1001, "type": "Organization"},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        installation = await get_installation("12345", private_pem, 99, client=client)
    assert installation.installation_id == 99
    assert installation.account_login == "acme-corp"
    assert installation.account_id == 1001


@pytest.mark.asyncio
async def test_list_installation_repositories() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/installation/repositories")
        assert request.headers.get("Authorization") == "Bearer ghs_test"
        return httpx.Response(
            200,
            json={
                "total_count": 1,
                "repositories": [
                    {
                        "id": 1,
                        "full_name": "acme/app",
                        "name": "app",
                        "html_url": "https://github.com/acme/app",
                    }
                ],
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        repos, total = await list_installation_repositories(
            "ghs_test",
            client=client,
        )
    assert total == 1
    assert len(repos) == 1
    assert repos[0].full_name == "acme/app"
