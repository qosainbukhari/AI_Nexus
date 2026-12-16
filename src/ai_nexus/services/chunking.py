"""Split long text into overlapping chunks for embedding.

Why chunk: an embedding summarises a whole text as one vector. A 50-page
document as a single vector is too blurry to match a specific question, and
too long to paste into the LLM prompt. Small chunks (~1000 chars) give precise
matches. Overlap keeps a sentence that straddles a boundary findable.
"""

import re

_SEPARATORS = ("\n\n", "\n", ". ", "? ", "! ", " ")


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Require chunk_size > 0 and 0 <= overlap < chunk_size")

    text = normalize_text(text)
    length = len(text)
    chunks: list[str] = []
    start = 0

    while start < length:
        end = min(start + chunk_size, length)

        if end < length:
            # Prefer to cut at a paragraph, line, sentence or word boundary
            # in the second half of the window.
            window = text[start:end]
            for separator in _SEPARATORS:
                index = window.rfind(separator)
                if index >= chunk_size // 2:
                    end = start + index + len(separator)
                    break

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= length:
            break

        next_start = max(end - overlap, start + 1)
        # Do not start the next chunk in the middle of a word.
        space = text.find(" ", next_start, end)
        start = space + 1 if space != -1 else next_start

    return chunks
