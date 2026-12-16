"""Vercel serverless entry point: serves the FastAPI app.

vercel.json rewrites /api/<rest> to this function as
/api/index?__path=/api/<rest>; the wrapper below restores the original path
before FastAPI routes the request.
"""

import os
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

# Only /tmp is writable on Vercel: keep model and library caches there.
os.environ.setdefault("HOME", "/tmp")
os.environ.setdefault("XDG_CACHE_HOME", "/tmp/.cache")
os.environ.setdefault("HF_HOME", "/tmp/.cache/huggingface")
os.environ.setdefault("EMBEDDING_CACHE_DIR", "/tmp/fastembed")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from ai_nexus.main import app as fastapi_app  # noqa: E402

PATH_PARAM = "__path"


async def app(scope, receive, send):  # type: ignore[no-untyped-def]
    if scope["type"] == "http":
        query = parse_qsl(scope.get("query_string", b"").decode(), keep_blank_values=True)
        original = next((v for k, v in query if k == PATH_PARAM), None)
        if original:
            rest = [(k, v) for k, v in query if k != PATH_PARAM]
            scope = dict(scope)
            scope["path"] = original
            scope["raw_path"] = original.encode()
            scope["query_string"] = urlencode(rest).encode()
    await fastapi_app(scope, receive, send)
