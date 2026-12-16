from conftest import bearer, create_user, login

HANDBOOK = (
    "Vacation policy: employees receive twenty vacation days per year.\n\n"
    "Expense policy: travel expenses are reimbursed within thirty days.\n\n"
    "Security policy: passwords must be rotated and never shared."
)


async def _upload(client, tokens, title="Handbook", content=HANDBOOK) -> dict:
    response = await client.post(
        "/documents", json={"title": title, "content": content}, headers=bearer(tokens)
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _new_conversation(client, tokens) -> dict:
    response = await client.post("/conversations", json={}, headers=bearer(tokens))
    return response.json()


async def test_document_upload_list_delete(client, user_tokens):
    _, tokens = user_tokens

    document = await _upload(client, tokens)
    assert document["chunk_count"] >= 1
    assert document["embedding_model"] == "fake-embeddings"

    listing = (await client.get("/documents", headers=bearer(tokens))).json()
    assert [d["id"] for d in listing] == [document["id"]]

    path = f"/documents/{document['id']}"
    assert (await client.delete(path, headers=bearer(tokens))).status_code == 204
    assert (await client.get(path, headers=bearer(tokens))).status_code == 404


async def test_document_too_long_rejected(client, user_tokens):
    _, tokens = user_tokens

    response = await client.post(
        "/documents",
        json={"title": "Big", "content": "a " * 150_000},
        headers=bearer(tokens),
    )

    assert response.status_code == 400


async def test_semantic_search_ranks_relevant_chunk_first(client, user_tokens):
    _, tokens = user_tokens
    long_doc = "\n\n".join(
        [
            "Vacation policy " * 40,
            "Expense reimbursement travel " * 40,
            "Security passwords rotation " * 40,
        ]
    )
    await _upload(client, tokens, content=long_doc)

    response = await client.get(
        "/search/documents",
        params={"q": "travel expense reimbursement", "min_similarity": 0.1},
        headers=bearer(tokens),
    )

    assert response.status_code == 200
    results = response.json()
    assert results, "expected at least one match"
    assert "Expense" in results[0]["content"]
    assert results == sorted(results, key=lambda r: r["similarity"], reverse=True)


async def test_search_is_isolated_per_user(client, user_tokens):
    _, owner_tokens = user_tokens
    await _upload(client, owner_tokens)

    other = await create_user()
    other_tokens = await login(client, other.email)

    response = await client.get(
        "/search/documents",
        params={"q": "vacation days", "min_similarity": 0.0},
        headers=bearer(other_tokens),
    )

    assert response.json() == []


async def test_rag_chat_uses_document_context(
    client, user_tokens, fake_llm, monkeypatch
):
    from ai_nexus.core.config import get_settings

    # The fake bag-of-words embedding scores lower than a real model.
    monkeypatch.setattr(get_settings(), "rag_min_similarity", 0.2)
    _, tokens = user_tokens
    await _upload(client, tokens)
    conversation = await _new_conversation(client, tokens)

    response = await client.post(
        f"/conversations/{conversation['id']}/messages",
        json={
            "content": "How many vacation days do employees get?",
            "use_documents": True,
        },
        headers=bearer(tokens),
    )

    assert response.status_code == 201, response.text
    sources = response.json()["sources"]
    assert sources and sources[0]["document_title"] == "Handbook"

    system_prompt = fake_llm.calls[0][0].content
    assert "<context>" in system_prompt
    assert "twenty vacation days" in system_prompt


async def test_rag_chat_without_relevant_documents(client, user_tokens, fake_llm):
    _, tokens = user_tokens
    conversation = await _new_conversation(client, tokens)

    response = await client.post(
        f"/conversations/{conversation['id']}/messages",
        json={"content": "Quantum chromodynamics?", "use_documents": True},
        headers=bearer(tokens),
    )

    assert response.status_code == 201
    assert response.json()["sources"] == []
    assert "no sufficiently relevant" in fake_llm.calls[0][0].content


async def test_message_semantic_search(client, user_tokens):
    _, tokens = user_tokens
    conversation = await _new_conversation(client, tokens)
    await client.post(
        f"/conversations/{conversation['id']}/messages",
        json={"content": "Recipe for banana bread"},
        headers=bearer(tokens),
    )

    response = await client.get(
        "/search/messages",
        params={"q": "banana bread", "min_similarity": 0.3},
        headers=bearer(tokens),
    )

    assert response.status_code == 200
    contents = [r["content"] for r in response.json()]
    assert "Recipe for banana bread" in contents


async def test_documents_unavailable_when_embeddings_disabled(client, user_tokens):
    from ai_nexus.main import app

    _, tokens = user_tokens
    app.state.embeddings = None

    response = await client.post(
        "/documents", json={"title": "t", "content": "c"}, headers=bearer(tokens)
    )

    assert response.status_code == 400
