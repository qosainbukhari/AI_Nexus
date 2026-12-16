from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from conftest import bearer, create_user, login
from sqlalchemy import select

from ai_nexus.core.security import decrypt_secret
from ai_nexus.models.oauth_connection import OAuthConnection
from ai_nexus.providers.oauth import GitHubOAuthProvider

CALLBACK = "/auth/oauth/github/callback"


def _github(account_id=7, email="octo@example.com", verified=True):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/oauth/access_token":
            return httpx.Response(
                200, json={"access_token": "gho_secret", "scope": "read:user"}
            )
        if request.url.path == "/user":
            return httpx.Response(
                200, json={"id": account_id, "login": "octo", "name": "Octo Cat"}
            )
        return httpx.Response(
            200, json=[{"email": email, "primary": True, "verified": verified}]
        )

    return GitHubOAuthProvider("id", "secret", transport=httpx.MockTransport(handler))


@pytest.fixture
def github(monkeypatch):
    holder = {"provider": _github()}
    monkeypatch.setattr(
        "ai_nexus.api.v1.routes.auth.get_oauth_provider",
        lambda name: holder["provider"],
    )
    return holder


async def _state(
    client, headers=None, method="GET", path="/auth/oauth/github/authorize"
) -> str:
    response = await client.request(method, path, headers=headers)
    assert response.status_code == 200, response.text
    url = response.json()["authorization_url"]
    return parse_qs(urlparse(url).query)["state"][0]


async def _callback(client, state: str):
    return await client.get(CALLBACK, params={"code": "c", "state": state})


async def test_oauth_signup_and_login(client, github, db_session):
    state = await _state(client)

    response = await _callback(client, state)
    assert response.status_code == 200, response.text
    tokens = response.json()

    me = (await client.get("/users/me", headers=bearer(tokens))).json()
    assert me["email"] == "octo@example.com" and me["name"] == "Octo Cat"

    connection = (await db_session.execute(select(OAuthConnection))).scalar_one()
    assert connection.access_token != "gho_secret"  # encrypted at rest
    assert decrypt_secret(connection.access_token) == "gho_secret"

    # Replaying the same callback (same state) fails: state is single-use.
    assert (await _callback(client, state)).status_code == 400

    # A second sign-in reuses the same account.
    again = await _callback(client, await _state(client))
    second_me = await client.get("/users/me", headers=bearer(again.json()))
    assert second_me.json()["id"] == me["id"]


async def test_oauth_unverified_email_rejected(client, github):
    github["provider"] = _github(verified=False)

    response = await _callback(client, await _state(client))

    assert response.status_code == 400


async def test_oauth_invalid_state(client, github):
    response = await _callback(client, "forged")
    assert response.status_code == 400


async def test_link_and_unlink(client, github, user_tokens):
    _, tokens = user_tokens
    github["provider"] = _github(account_id=99, email="other@example.com")

    state = await _state(client, bearer(tokens), "POST", "/auth/oauth/github/link")
    assert (await _callback(client, state)).status_code == 200

    connections = (await client.get("/users/me/oauth", headers=bearer(tokens))).json()
    assert [c["provider"] for c in connections] == ["github"]

    unlink = await client.delete("/users/me/oauth/github", headers=bearer(tokens))
    assert unlink.status_code == 204
    assert (await client.get("/users/me/oauth", headers=bearer(tokens))).json() == []


async def test_cannot_link_account_owned_by_someone_else(client, github):
    # The first user signs up with GitHub account 7.
    await _callback(client, await _state(client))

    other = await create_user()
    other_tokens = await login(client, other.email)
    state = await _state(
        client, bearer(other_tokens), "POST", "/auth/oauth/github/link"
    )

    assert (await _callback(client, state)).status_code == 409


async def test_oauth_only_user_cannot_unlink_last_method(client, github):
    tokens = (await _callback(client, await _state(client))).json()

    response = await client.delete("/users/me/oauth/github", headers=bearer(tokens))
    assert response.status_code == 400

    # Setting a password is allowed without a current password.
    set_password = await client.post(
        "/users/me/password",
        json={"new_password": "FreshPass123!"},
        headers=bearer(tokens),
    )
    assert set_password.status_code == 204


async def test_unsupported_provider(client):
    response = await client.get("/auth/oauth/myspace/authorize")
    assert response.status_code == 404


async def test_configured_providers_listed(client):
    response = await client.get("/auth/oauth/providers")

    # conftest configures GitHub only.
    assert response.status_code == 200
    assert response.json() == ["github"]
