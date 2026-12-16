import pytest

from ai_nexus.services.chunking import chunk_text, normalize_text


def test_short_text_is_one_chunk():
    assert chunk_text("Hello world.", chunk_size=200, overlap=20) == ["Hello world."]


def test_empty_text_has_no_chunks():
    assert chunk_text("   \n\n  ", chunk_size=200, overlap=20) == []


def test_chunks_respect_size_and_cover_text():
    words = [f"word{i}" for i in range(500)]
    text = " ".join(words)

    chunks = chunk_text(text, chunk_size=200, overlap=40)

    assert len(chunks) > 1
    assert all(len(chunk) <= 200 for chunk in chunks)
    joined = " ".join(chunks)
    assert all(word in joined for word in words)


def test_chunks_overlap():
    text = " ".join(f"w{i}" for i in range(300))

    chunks = chunk_text(text, chunk_size=200, overlap=50)

    first_tail = chunks[0].split()[-3:]
    assert any(word in chunks[1].split() for word in first_tail)


def test_prefers_paragraph_boundaries():
    text = ("A" * 150) + "\n\n" + ("B" * 150)

    chunks = chunk_text(text, chunk_size=200, overlap=0)

    assert chunks[0] == "A" * 150
    assert chunks[1] == "B" * 150


def test_normalize_text_collapses_whitespace():
    assert normalize_text("a \t b\r\n\n\n\nc") == "a b\n\nc"


@pytest.mark.parametrize("size, overlap", [(0, 0), (100, 100), (100, -1)])
def test_invalid_parameters(size, overlap):
    with pytest.raises(ValueError):
        chunk_text("text", chunk_size=size, overlap=overlap)
