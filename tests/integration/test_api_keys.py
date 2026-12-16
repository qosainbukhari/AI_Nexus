from conftest import bearer
from sqlalchemy import select

from ai_nexus.models.usage_log import UsageLog


async def _create_key(client, tokens, **extra) -> dict:
    response = await client.post(
        "/api-keys", json={"name": "CI script", **extra}, headers=bearer(tokens)
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_list_and_use_api_key(client, user_tokens, db_session):
    _, tokens = user_tokens

    created = await _create_key(client, tokens, expires_in_days=30)
    raw_key = created["api_key"]
    assert raw_key.startswith("nxk_")
    assert created["key_prefix"] == raw_key[:12]
    assert created["expires_at"] is not None

    listing = (await client.get("/api-keys", headers=bearer(tokens))).json()
    assert len(listing) == 1 and "api_key" not in listing[0]

    headers = {"X-API-Key": raw_key}
    conversation = await client.post("/conversations", json={}, headers=headers)
    assert conversation.status_code == 201

    chat = await client.post("/ai/complete", json={"prompt": "hi"}, headers=headers)
    assert chat.status_code == 200

    log = (await db_session.execute(select(UsageLog))).scalar_one()
    assert str(log.api_key_id) == created["id"]

    refreshed = (await client.get("/api-keys", headers=bearer(tokens))).json()[0]
    assert refreshed["last_used_at"] is not None


async def test_api_key_cannot_manage_keys_or_account(client, user_tokens):
    _, tokens = user_tokens
    headers = {"X-API-Key": (await _create_key(client, tokens))["api_key"]}

    assert (await client.get("/api-keys", headers=headers)).status_code == 401
    assert (await client.get("/users/me", headers=headers)).status_code == 401
    assert (await client.post("/auth/logout-all", headers=headers)).status_code == 401


async def test_revoked_or_unknown_key_rejected(client, user_tokens):
    _, tokens = user_tokens
    created = await _create_key(client, tokens)

    revoked = await client.delete(f"/api-keys/{created['id']}", headers=bearer(tokens))
    assert revoked.json()["is_active"] is False

    for key in (created["api_key"], "nxk_unknown"):
        response = await client.get("/conversations", headers={"X-API-Key": key})
        assert response.status_code == 401


async def test_api_key_limit(client, user_tokens):
    _, tokens = user_tokens

    for _ in range(10):
        await _create_key(client, tokens)

    response = await client.post(
        "/api-keys", json={"name": "one too many"}, headers=bearer(tokens)
    )
    assert response.status_code == 400
