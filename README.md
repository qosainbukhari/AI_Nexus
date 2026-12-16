# AI Nexus

AI Nexus is a production-minded AI backend built with FastAPI. It's a modular monolith: one deployable application, internally divided into layers. It provides:

- **Accounts and security:** registration, login with JWT, refresh-token rotation with reuse detection, logout and "log out everywhere", role-based access control (RBAC), admin suspension and OAuth (GitHub and Google).
- **AI chat:** conversations with message history using the Groq LLM API, plus one-off completions.
- **RAG:** upload text documents. They're split into chunks, embedded on the CPU and searched with pgvector, so the AI can answer from your own documents and cite them.
- **Semantic search** over your documents and your own chat history.
- **API keys** for scripts and integrations, with usage tracking per key.
- **Rate limiting and caching** backed by Redis.

## Tech stack

| Area | Choice |
|---|---|
| Language | Python 3.12, `uv` |
| API | FastAPI, Pydantic v2 |
| Database | PostgreSQL (Neon) + pgvector, SQLAlchemy 2.0 async, Alembic |
| Cache and sessions | Redis (`redis.asyncio`, Lua scripts) |
| Auth | PyJWT (HS256), Argon2id via `pwdlib`, OAuth 2.0 + PKCE |
| LLM | Groq (`openai/gpt-oss-20b` by default) |
| Embeddings | `fastembed` with `BAAI/bge-small-en-v1.5` (384 dimensions, CPU only, no API key) |
| Quality | pytest, Ruff, mypy |

## Quick start

```bash
# 1. Install dependencies
uv sync

# 2. Configure the environment
cp .env.example .env        # then fill in DATABASE_URL, REDIS_URL, JWT_SECRET_KEY, GROQ_API_KEY

# 3. Create or upgrade the database schema
uv run alembic upgrade head

# 4. Run the API
uv run uvicorn ai_nexus.main:app --reload
```

Then open the interactive API docs at <http://localhost:8000/docs>.

Generate secrets with these commands:

```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(64))"                               # JWT_SECRET_KEY
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # OAUTH_TOKEN_ENCRYPTION_KEY
```

The first document upload or search downloads the embedding model (about 130 MB) and caches it. On Windows, `onnxruntime` is pinned below 1.21 because newer builds need a newer Visual C++ runtime than many machines have.

### Making a user an admin

No API creates admins; this is deliberate. Promote a user directly in the database:

```sql
UPDATE users SET role = 'admin' WHERE email = 'you@example.com';
```

## Frontend (React)

The `frontend/` folder holds a React + TypeScript app built with Vite. It has these pages:

- **Sign-in:** email and password, or GitHub/Google.
- **Chat:** conversations, with a "Use my documents" switch for RAG and source badges on answers.
- **Documents:** upload text or .txt/.md files, and run semantic search over documents or chat history.
- **Settings:** profile, password, usage, API keys, connected accounts, and "sign out everywhere".
- **Admin:** list users and suspend accounts.

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (needs the API on :8000)
npm run build      # production build in frontend/dist
```

In development, Vite forwards `/api` to `http://localhost:8000`, so CORS isn't involved. When the frontend is deployed separately, set `VITE_API_BASE_URL` (see `frontend/.env.example`) and add the frontend's address to the backend's `CORS_ORIGINS`.

**How the frontend handles tokens.** The access token is kept only in memory. The refresh token is stored in `localStorage`, so a page reload keeps you signed in. Refreshes are serialized across browser tabs with a Web Lock, so the backend's reuse detection never logs you out by accident. Model output is rendered as Markdown without raw HTML.

## Configuration

All settings live in `.env`. See [`.env.example`](.env.example) for every option with comments. Key points:

- **Unknown variables are rejected.** A typo such as `GROK_API` stops the app at startup instead of being silently ignored.
- **Validation errors never print secret values.**
- **AI is optional:** without `GROQ_API_KEY`, the AI endpoints return `503`.
- **Embeddings can be switched off** with `EMBEDDINGS_ENABLED=false`. Documents and search then return `400`.
- **OAuth** is enabled per provider by setting its client ID and secret, plus `OAUTH_TOKEN_ENCRYPTION_KEY`.

## API overview (`/api/v1`)

| Area | Endpoints | Auth |
|---|---|---|
| Health | `GET /health/`, `/health/live`, `/health/ready` | none |
| Auth | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/logout-all` | none / JWT |
| OAuth | `GET /auth/oauth/{provider}/authorize`, `POST /auth/oauth/{provider}/link`, `GET /auth/oauth/{provider}/callback` | none / JWT |
| Account | `GET/PATCH /users/me`, `POST /users/me/password`, `GET /users/me/usage`, `GET /users/me/oauth`, `DELETE /users/me/oauth/{provider}` | JWT |
| Admin | `GET /admin/users`, `GET /admin/users/{id}`, `PATCH /admin/users/{id}/status` | JWT + admin role |
| API keys | `POST/GET /api-keys`, `DELETE /api-keys/{id}` | JWT |
| AI | `POST /ai/complete` | JWT or API key |
| Conversations | `POST/GET /conversations`, `GET/PATCH/DELETE /conversations/{id}`, `GET/POST /conversations/{id}/messages` | JWT or API key |
| Documents | `POST/GET /documents`, `GET/DELETE /documents/{id}` | JWT or API key |
| Search | `GET /search/documents?q=`, `GET /search/messages?q=` | JWT or API key |

**Authentication headers.** Send a JWT as `Authorization: Bearer <access_token>`, or an API key as `X-API-Key: nxk_...`. An API key can't manage keys, change the account or use admin routes.

**Using your documents in chat.** Send a message with `"use_documents": true` to `POST /conversations/{id}/messages`. The response includes `sources`, which lists the document chunks the answer was based on.

**Error format.** Every error has the same shape:

```json
{ "success": false, "error": { "code": "RATE_LIMITED", "message": "..." } }
```

## Testing

```bash
uv run pytest            # the full suite (unit + integration)
uv run ruff check src tests alembic
uv run mypy src
```

The tests never touch your real services:

- **PostgreSQL:** a throw-away embedded server with pgvector (`pgserver`) is started automatically. Set `TEST_DATABASE_URL` to use another server instead.
- **Redis:** `fakeredis`, which executes the real Lua scripts.
- **LLM and embeddings:** deterministic fakes, so there are no network calls and no model download.

The test run also applies the real Alembic migrations (up, down, then up again). It checks that they match the models exactly.

## Deployment (Vercel)

The frontend and the API are deployed together as one Vercel project, so the browser calls the API on the same origin (`/api/v1`) and no CORS setup is needed. Live: https://ai-nexus-opal-eta.vercel.app

```bash
python deploy/build_vercel.py                  # assembles .vercel-build/
npx vercel deploy --prod --cwd .vercel-build   # deploys it
```

- `deploy/vercel/api/index.py` is the serverless entry point. It routes `/api/*` to FastAPI and points model caches to `/tmp`, the only writable folder.
- `deploy/vercel/requirements.txt` lists runtime dependencies only.
- On Vercel (`VERCEL=1`) the app runs in serverless mode: no connection pool, per-request Redis and Groq clients, console-only logging, and the client IP taken from `X-Real-IP` for rate limiting.
- Production environment variables are set in the Vercel project: `DATABASE_URL`, `REDIS_URL`, `GROQ_API_KEY`, `JWT_SECRET_KEY`, `JWT_ISSUER`, `JWT_AUDIENCE`, `APP_ENV=production`.
- Run database migrations from your machine (`uv run alembic upgrade head`) before deploying schema changes.
- The first semantic search after a cold start downloads the embedding model (about 15 s); later requests are fast.

## Documentation

- [docs/architecture.md](docs/architecture.md): layers, request flow, security design, Redis key layout and RAG pipeline.
- [docs/PROGRESS.md](docs/PROGRESS.md): development progress record.
