import pytest
from conftest import PASSWORD, bearer, create_user, login


async def test_register_login_me(client):
    response = await client.post(
        "/auth/register",
        json={"name": "Ali Khan", "email": "ALI@Example.com", "password": PASSWORD},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "ali@example.com"
    assert "hashed_password" not in body and "password" not in body

    duplicate = await client.post(
        "/auth/register",
        json={"name": "Ali Khan", "email": "ali@example.com", "password": PASSWORD},
    )
    assert duplicate.status_code == 409

    tokens = await login(client, "ali@example.com")
    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] == 15 * 60

    me = await client.get("/users/me", headers=bearer(tokens))
    assert me.status_code == 200
    assert me.json()["email"] == "ali@example.com"


async def test_register_rejects_role_field(client):
    response = await client.post(
        "/auth/register",
        json={
            "name": "Eve",
            "email": "eve@example.com",
            "password": PASSWORD,
            "role": "admin",
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "email, password", [("nobody@example.com", PASSWORD), (None, "wrong-password")]
)
async def test_login_failures_are_identical(client, email, password):
    user = await create_user()

    response = await client.post(
        "/auth/login", json={"email": email or user.email, "password": password}
    )

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Invalid email or password"
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_suspended_user_cannot_login(client):
    user = await create_user(is_active=False)

    response = await client.post(
        "/auth/login", json={"email": user.email, "password": PASSWORD}
    )

    assert response.status_code == 401


async def test_protected_route_requires_token(client):
    assert (await client.get("/users/me")).status_code == 401
    bad = await client.get("/users/me", headers={"Authorization": "Bearer nonsense"})
    assert bad.status_code == 401


async def test_refresh_rotation_and_reuse_detection(client, user_tokens):
    _, tokens = user_tokens

    rotated = await client.post(
        "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert rotated.status_code == 200
    new_tokens = rotated.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]
    assert (
        await client.get("/users/me", headers=bearer(new_tokens))
    ).status_code == 200

    # The old refresh token is used again -> theft detected.
    reused = await client.post(
        "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert reused.status_code == 401

    # ...and the newest token of that family is revoked as well.
    after = await client.post(
        "/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert after.status_code == 401


async def test_refresh_with_unknown_token(client):
    response = await client.post("/auth/refresh", json={"refresh_token": "x" * 43})
    assert response.status_code == 401


async def test_refresh_for_suspended_user(client, user_tokens, db_session):
    user, tokens = user_tokens
    db_user = await db_session.get(type(user), user.id)
    db_user.is_active = False
    await db_session.commit()

    response = await client.post(
        "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert response.status_code == 401


async def test_logout_revokes_access_and_refresh(client, user_tokens):
    _, tokens = user_tokens

    response = await client.post(
        "/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=bearer(tokens),
    )
    assert response.status_code == 204

    assert (await client.get("/users/me", headers=bearer(tokens))).status_code == 401
    refresh = await client.post(
        "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh.status_code == 401


async def test_logout_cannot_revoke_someone_elses_session(client, user_tokens):
    _, victim_tokens = user_tokens
    attacker = await create_user()
    attacker_tokens = await login(client, attacker.email)

    await client.post(
        "/auth/logout",
        json={"refresh_token": victim_tokens["refresh_token"]},
        headers=bearer(attacker_tokens),
    )

    refresh = await client.post(
        "/auth/refresh", json={"refresh_token": victim_tokens["refresh_token"]}
    )
    assert refresh.status_code == 200


async def test_logout_all_devices(client):
    user = await create_user()
    device_a = await login(client, user.email)
    device_b = await login(client, user.email)

    response = await client.post("/auth/logout-all", headers=bearer(device_a))
    assert response.status_code == 204

    for tokens in (device_a, device_b):
        assert (
            await client.get("/users/me", headers=bearer(tokens))
        ).status_code == 401
        refresh = await client.post(
            "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        assert refresh.status_code == 401


async def _bad_login(client):
    return await client.post(
        "/auth/login", json={"email": "x@example.com", "password": "nope"}
    )


async def test_login_rate_limit(client):
    statuses = [(await _bad_login(client)).status_code for _ in range(11)]

    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429


async def test_rate_limit_response_has_retry_after(client):
    for _ in range(10):
        await _bad_login(client)

    response = await _bad_login(client)

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    assert response.json()["error"]["code"] == "RATE_LIMITED"
