# AI Nexus development progress record

Last updated: 2026-12-16

## Current status

The backend is complete, covering Stages 10 to 18.

**Not started:** Docker, the React/Next.js frontend and deployment. These were intentionally deferred.

**Next exact step:** Docker, then the frontend (both deferred until you ask).

## Stages

| Stage | Status | Notes |
|---|---|---|
| 1–9 | Done (earlier) | Foundation, DB, registration, JWT, RBAC. Two admin bugs fixed now (see below). |
| 10.8.3 Lua rotation script | Done, verified | Runs on fakeredis (tests) and on the real Redis (live check). |
| 10.8.4 Repository integration | Done | `SessionRepository.rotate_refresh_token` |
| 10.8.5–10.8.6 Refresh service and endpoint | Done | `POST /auth/refresh`; absolute expiry |
| 10.8.7 Verification | Done | Unit, concurrency (10 parallel requests) and end-to-end tests |
| 10.9 Logout and revocation | Done | logout, logout-all, password change and suspension revoke sessions |
| 10.10 Rate limiting | Done | Lua fixed window; auth by IP, AI by user; 429 + `Retry-After` |
| 10.11 Caching | Done | Redis cache for query embeddings |
| 10.12 Git checkpoint | Done | Branch `feature/backend-complete` |
| 11 Groq integration | Done, live-verified | `GroqProvider`, error mapping, usage logging, `POST /ai/complete` |
| 12 Conversations and messages | Done | CRUD, ownership, history, AI replies |
| 13 Semantic search and RAG | Done | fastembed, pgvector HNSW, chunking, grounded prompts, citations |
| 14 API keys | Done | hashing, validation, revocation, limits, usage tracking |
| 15 OAuth | Done (provider calls mocked in tests) | GitHub and Google, PKCE, linking and unlinking, encrypted tokens |
| 16 Testing | Done | Unit and integration tests; real Postgres + pgvector and real migrations |
| 17 Code quality | Done | Ruff clean, mypy clean (78 files) |
| 18 Documentation | Done | README, architecture, .env.example |

## Bugs found and fixed

1. **`UserRepository.get_all` / `update_status`** were indented at module level, outside the class, so `/admin/users` crashed. Fixed.
2. **`AdminService.update_user_status`** had the same problem. Fixed.
3. **Old tests didn't match the code** (`AuthService(session)` without Redis, expected response shapes). Rewritten.
4. **"Log out everywhere" race:** an access token issued in the same second as the revocation stayed valid. Now treated as revoked.
5. **Redis TLS options** were passed even for `redis://` URLs. They're now only used for `rediss://`.
6. **`.env` problems:** `Grok_api` renamed to `GROQ_API_KEY`, and the empty `REDIS_MAX_CONNECTIONS` set to `10`.
7. **Configuration errors printed secret values.** `hide_input_in_errors=True` now prevents this.
8. **The Groq model `llama-3.3-70b-versatile` isn't available to this key.** The default is now `openai/gpt-oss-20b`.
9. **On this Windows machine, `onnxruntime` 1.32 crashed on import.** Pinned below 1.21 on Windows only.

## Key decisions

- **Absolute refresh expiry** rather than sliding.
- **Revocation checks fail closed; rate limiting fails open.**
- **Local CPU embeddings:** Groq has no embeddings endpoint, and a local model needs no GPU or extra API key.
- **The LLM is called before saving anything,** so a failure leaves no half-finished chat turn.
- **OAuth only auto-links provider-verified emails.**
- **API keys can't manage the account,** API keys, or admin routes.

## Dependencies added

| Type | Packages |
|---|---|
| Runtime | `fastembed`, `cryptography`, `onnxruntime<1.21` (Windows only) |
| Dev | `fakeredis[lua]`, `pgserver`, `mypy` |

`requires-python` is now `>=3.12,<3.13`.

## Verification evidence

| Check | Result |
|---|---|
| `uv run pytest` | all tests pass |
| Live Groq call | `openai/gpt-oss-20b` answered in about 0.75 s |
| Live Redis | rotate → `rotated`, reuse → `reused`, then → `revoked`; rate limit OK |
| Neon migration `3c5a9e1f2b7d` | applied; Neon is at head |
| Live end-to-end run (real app) | ready → register → login → Groq chat → refresh 200 → reuse 401; test user deleted |
| Real embedding model | about 12 s first load, 384 dimensions, related text 0.91 vs unrelated 0.46 |
