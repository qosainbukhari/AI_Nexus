from conftest import bearer, create_user, llm_error, login
from sqlalchemy import select

from ai_nexus.models.usage_log import UsageLog


async def _conversation(client, tokens, title=None) -> dict:
    response = await client.post(
        "/conversations", json={"title": title} if title else {}, headers=bearer(tokens)
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_conversation_crud(client, user_tokens):
    _, tokens = user_tokens

    created = await _conversation(client, tokens, "Planning")
    assert created["title"] == "Planning"

    listing = await client.get("/conversations", headers=bearer(tokens))
    assert [c["id"] for c in listing.json()] == [created["id"]]

    renamed = await client.patch(
        f"/conversations/{created['id']}",
        json={"title": "Renamed"},
        headers=bearer(tokens),
    )
    assert renamed.json()["title"] == "Renamed"

    deleted = await client.delete(
        f"/conversations/{created['id']}", headers=bearer(tokens)
    )
    assert deleted.status_code == 204
    missing = await client.get(
        f"/conversations/{created['id']}", headers=bearer(tokens)
    )
    assert missing.status_code == 404


async def test_users_cannot_see_each_others_conversations(client, user_tokens):
    _, owner_tokens = user_tokens
    conversation = await _conversation(client, owner_tokens)
    path = f"/conversations/{conversation['id']}"

    other = await create_user()
    other_tokens = await login(client, other.email)

    for method, url, body in [
        ("GET", path, None),
        ("PATCH", path, {"title": "hacked"}),
        ("DELETE", path, None),
        ("GET", f"{path}/messages", None),
        ("POST", f"{path}/messages", {"content": "hi"}),
    ]:
        response = await client.request(
            method, url, json=body, headers=bearer(other_tokens)
        )
        assert response.status_code == 404, (method, url)

    listing = await client.get("/conversations", headers=bearer(other_tokens))
    assert listing.json() == []


async def test_chat_saves_messages_and_uses_history(
    client, user_tokens, fake_llm, db_session
):
    _, tokens = user_tokens
    conversation = await _conversation(client, tokens)
    path = f"/conversations/{conversation['id']}/messages"

    first = await client.post(
        path, json={"content": "My name is Sara"}, headers=bearer(tokens)
    )
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["user_message"]["role"] == "user"
    assert body["assistant_message"]["content"] == "Echo: My name is Sara"
    assert body["assistant_message"]["model"] == "fake-model"

    await client.post(
        path, json={"content": "What is my name?"}, headers=bearer(tokens)
    )

    # The second call received the earlier turn as history.
    second_prompt = fake_llm.calls[1]
    assert second_prompt[0].role == "system"
    assert [m.content for m in second_prompt[1:]] == [
        "My name is Sara",
        "Echo: My name is Sara",
        "What is my name?",
    ]

    messages = (await client.get(path, headers=bearer(tokens))).json()
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]

    # The first message became the title.
    updated = await client.get(
        f"/conversations/{conversation['id']}", headers=bearer(tokens)
    )
    assert updated.json()["title"] == "My name is Sara"

    logs = (await db_session.execute(select(UsageLog))).scalars().all()
    assert len(logs) == 2 and all(log.status == "success" for log in logs)

    usage = (await client.get("/users/me/usage", headers=bearer(tokens))).json()
    assert usage == {
        "total_requests": 2,
        "successful_requests": 2,
        "failed_requests": 0,
        "input_tokens": 20,
        "output_tokens": 10,
    }


async def test_llm_failure_saves_nothing_and_logs_failure(
    client, user_tokens, fake_llm, db_session
):
    _, tokens = user_tokens
    conversation = await _conversation(client, tokens)
    path = f"/conversations/{conversation['id']}/messages"
    fake_llm.error = llm_error()

    response = await client.post(
        path, json={"content": "hello"}, headers=bearer(tokens)
    )

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "AI_PROVIDER_TIMEOUT"

    messages = await client.get(path, headers=bearer(tokens))
    assert messages.json() == []

    logs = (await db_session.execute(select(UsageLog))).scalars().all()
    assert [log.status for log in logs] == ["failed"]


async def test_llm_not_configured(client, user_tokens):
    from ai_nexus.main import app

    _, tokens = user_tokens
    app.state.llm = None

    response = await client.post(
        "/ai/complete", json={"prompt": "hi"}, headers=bearer(tokens)
    )

    assert response.status_code == 503


async def test_one_off_completion(client, user_tokens):
    _, tokens = user_tokens

    response = await client.post(
        "/ai/complete", json={"prompt": "Ping"}, headers=bearer(tokens)
    )

    assert response.status_code == 200
    assert response.json()["content"] == "Echo: Ping"


async def test_chat_rate_limit(client, user_tokens):
    _, tokens = user_tokens

    statuses = []
    for _ in range(21):
        response = await client.post(
            "/ai/complete", json={"prompt": "x"}, headers=bearer(tokens)
        )
        statuses.append(response.status_code)

    assert statuses.count(200) == 20
    assert statuses[-1] == 429
