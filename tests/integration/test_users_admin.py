from conftest import PASSWORD, bearer, create_user, login


async def test_update_profile(client, user_tokens):
    _, tokens = user_tokens

    response = await client.patch(
        "/users/me", json={"name": "New Name"}, headers=bearer(tokens)
    )

    assert response.status_code == 200
    assert response.json()["name"] == "New Name"


async def test_change_password_logs_out_everywhere(client, user_tokens):
    user, tokens = user_tokens

    wrong = await client.post(
        "/users/me/password",
        json={"current_password": "wrong-one", "new_password": "BrandNew123!"},
        headers=bearer(tokens),
    )
    assert wrong.status_code == 401

    ok = await client.post(
        "/users/me/password",
        json={"current_password": PASSWORD, "new_password": "BrandNew123!"},
        headers=bearer(tokens),
    )
    assert ok.status_code == 204

    assert (await client.get("/users/me", headers=bearer(tokens))).status_code == 401
    old_login = await client.post(
        "/auth/login", json={"email": user.email, "password": PASSWORD}
    )
    assert old_login.status_code == 401
    await login(client, user.email, "BrandNew123!")


async def test_non_admin_cannot_use_admin_routes(client, user_tokens):
    _, tokens = user_tokens

    assert (await client.get("/admin/users", headers=bearer(tokens))).status_code == 403


async def test_admin_lists_and_suspends_user(client):
    admin = await create_user(role="admin")
    admin_tokens = await login(client, admin.email)
    target = await create_user()
    target_tokens = await login(client, target.email)

    listing = await client.get("/admin/users?limit=10", headers=bearer(admin_tokens))
    assert listing.status_code == 200
    assert {u["email"] for u in listing.json()} >= {admin.email, target.email}

    one = await client.get(f"/admin/users/{target.id}", headers=bearer(admin_tokens))
    assert one.status_code == 200

    suspend = await client.patch(
        f"/admin/users/{target.id}/status",
        json={"is_active": False},
        headers=bearer(admin_tokens),
    )
    assert suspend.status_code == 200
    assert suspend.json()["is_active"] is False

    # The suspended user's sessions stop working immediately.
    me = await client.get("/users/me", headers=bearer(target_tokens))
    assert me.status_code == 401
    refresh = await client.post(
        "/auth/refresh", json={"refresh_token": target_tokens["refresh_token"]}
    )
    assert refresh.status_code == 401


async def test_admin_cannot_suspend_self_or_admins(client):
    admin = await create_user(role="admin")
    other_admin = await create_user(role="admin")
    tokens = await login(client, admin.email)

    for target in (admin, other_admin):
        response = await client.patch(
            f"/admin/users/{target.id}/status",
            json={"is_active": False},
            headers=bearer(tokens),
        )
        assert response.status_code == 403


async def test_admin_unknown_user(client):
    admin = await create_user(role="admin")
    tokens = await login(client, admin.email)

    response = await client.get(
        "/admin/users/00000000-0000-0000-0000-000000000000", headers=bearer(tokens)
    )
    assert response.status_code == 404
