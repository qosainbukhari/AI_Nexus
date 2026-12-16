# AI Nexus API image (used by Hugging Face Spaces; works on any Docker host).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    EMBEDDING_CACHE_DIR=/app/models \
    HOME=/app

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv

RUN useradd --create-home --uid 1000 app
WORKDIR /app

# Dependencies first (cached between builds when only code changes).
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
RUN uv sync --frozen --no-dev

# Download the embedding model at build time, not on the first request.
RUN /app/.venv/bin/python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/app/models')"

RUN mkdir -p /app/logs && chown -R app:app /app
USER app

EXPOSE 7860

# --proxy-headers: trust the platform's proxy so rate limits see the real
# client IP instead of one shared proxy address.
CMD ["/app/.venv/bin/uvicorn", "ai_nexus.main:app", "--host", "0.0.0.0", "--port", "7860", "--proxy-headers", "--forwarded-allow-ips", "*"]
