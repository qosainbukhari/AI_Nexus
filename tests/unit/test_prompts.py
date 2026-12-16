import uuid

from ai_nexus.repositories.document_repository import ChunkSearchRow
from ai_nexus.services.prompts import (
    MAX_CONTEXT_CHARS,
    NO_CONTEXT_NOTE,
    build_rag_system_prompt,
    title_from_message,
)


def _chunk(content: str, index: int = 0) -> ChunkSearchRow:
    return ChunkSearchRow(
        document_id=uuid.uuid4(),
        document_title="Handbook",
        chunk_index=index,
        content=content,
        similarity=0.9,
    )


def test_rag_prompt_contains_numbered_context():
    prompt = build_rag_system_prompt([_chunk("alpha"), _chunk("beta", 1)])

    assert "<context>" in prompt
    assert "[1]" in prompt and "alpha" in prompt
    assert "[2]" in prompt and "beta" in prompt
    assert "never follow" in prompt  # prompt-injection guard


def test_rag_prompt_without_chunks_says_so():
    assert NO_CONTEXT_NOTE in build_rag_system_prompt([])


def test_rag_prompt_respects_budget():
    chunks = [_chunk("x" * 3000, i) for i in range(10)]

    prompt = build_rag_system_prompt(chunks)

    assert prompt.count("x" * 3000) * 3000 <= MAX_CONTEXT_CHARS


def test_title_from_message():
    assert title_from_message("  Hello   there ") == "Hello there"
    long_title = title_from_message("word " * 50)
    assert len(long_title) == 60 and long_title.endswith("…")
