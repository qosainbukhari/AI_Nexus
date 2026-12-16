# AI Nexus architecture

AI Nexus is a **modular monolith**: one deployable FastAPI application, with clear internal layers. It doesn't use microservices; a single app is simpler to run, debug and deploy on free tiers.

## Request flow

```
HTTP request
  → Route            (api/v1/routes)      HTTP only: parse input, call one service, shape the response
  → Dependencies     (dependencies/)      DB session, Redis, auth (JWT / API key), RBAC, rate limits
  → Schemas          (schemas/)           Pydantic validation; extra fields are rejected
  → Service          (services/)          business rules and transactions (commit / rollback)
  → Repository       (repositories/)      the only place that talks to Postgres or Redis
  → Provider         (providers/)         external systems: Groq, embeddings model, OAuth
```

The rule each layer follows: routes contain no business logic, and services contain no SQL or Redis commands. Every database query that touches user data filters by `user_id`. A user who requests another user's object gets `404`, not `403`, so the response doesn't even reveal that the object exists.

## Folder map

| Folder | Contents |
|---|---|
| `core/` | config, security (JWT, Argon2, API-key hashing, Fernet encryption), exceptions and handlers, logging, lifespan |
| `db/` | SQLAlchemy engine and session, Redis client, Lua scripts, base model |
| `models/` | `User`, `Conversation`, `Message`, `Document`, `DocumentChunk`, `ApiKey`, `OAuthConnection`, `UsageLog` |
| `providers/` | `LLMProvider` protocol + `GroqProvider`, `FastEmbedProvider`, OAuth clients for GitHub and Google |
| `services/` | auth, user, admin, api_key, oauth, ai, conversation, document, embedding, chunking, prompts |

## Authentication and sessions

### Tokens

**Access token**
- A JWT with HS256, valid for 15 minutes.
- Claims: `sub`, `iat`, `exp`, `jti`, `iss`, `aud` and `type=access`.

**Refresh token**
- 32 random bytes. It's opaque: it is not a JWT.
- Only its SHA-256 hash is stored, in Redis.

### Refresh-token rotation

Every call to `/auth/refresh` consumes the old refresh token and issues a new one. All tokens descended from one login share a `family_id`.

**Absolute expiry.** A new token keeps the family's original `expires_at`, so a session can't be extended beyond 7 days from login.

**Atomicity.** The rotation runs as one Redis Lua script, `ROTATE_REFRESH_TOKEN_LUA`. Redis executes a script without running any other command in the middle. If two requests present the same token at the same moment, exactly one succeeds. A test runs 10 at once and checks this.

**Reuse detection.** A consumed token is kept, marked `"consumed"`, rather than deleted. If it's presented again, someone must have a copy of it. The script then revokes the whole family, which logs out both the attacker and the victim's session.

### Revocation

| Action | Effect |
|---|---|
| Logout | Revokes the current family, and blocklists the access token's `jti` for its remaining lifetime |
| Log out everywhere, password change, admin suspension | Revokes every family of the user, and rejects every access token issued at or before that moment |

### Redis keys

| Key | Purpose | TTL |
|---|---|---|
| `refresh:{sha256(token)}` | refresh session JSON | until the family expires |
| `refresh_family:{family_id}` | family-revoked marker | refresh lifetime |
| `user_families:{user_id}` | set of a user's families | refresh lifetime |
| `access_blocklist:{jti}` | one revoked access token | the token's remaining lifetime |
| `access_revoked_before:{user_id}` | "tokens issued at or before this time are revoked" | access lifetime |
| `ratelimit:{scope}:{identity}` | fixed-window counter (Lua `INCR` + `EXPIRE`) | 60 s |
| `oauth_state:{state}` | OAuth state + PKCE verifier, single-use (`GETDEL`) | 10 min |
| `cache:embedding:query:{sha256}` | cached query embedding | 1 h |

### Failure policy when Redis is down

| Feature | Policy | Why |
|---|---|---|
| Token revocation checks | Fail closed (503) | An unchecked token can't be trusted |
| Rate limiting | Fail open (logged) | An outage shouldn't lock everyone out |
| Cache | Ignored | The value is simply recomputed |

## API keys

- **Format:** `nxk_` followed by 32 random bytes.
- **Storage:** SHA-256 only. A hash is enough because the key is random and long. Argon2 is needed for passwords because humans pick guessable ones.
- **Display:** the first 12 characters are kept so you can recognise a key in a list.
- **Permissions:** API keys can call AI, conversation, document and search endpoints. They can't manage keys, change the account or use admin routes.
- **Tracking:** every LLM call records the `api_key_id` in `usage_logs`. `last_used_at` is updated at most once per minute.

## AI, RAG and search

### Chat

When a user sends a message, `ConversationService.send_message` does the following:

1. Loads the conversation; it must belong to the caller.
2. Loads the last `CHAT_HISTORY_LIMIT` messages as memory.
3. Optionally runs **RAG**:
   - Embeds the question (cached in Redis).
   - Runs a pgvector cosine search over the user's chunks, with `top_k` and a minimum similarity.
   - Builds the system prompt with numbered `<context>` excerpts, an instruction to treat the excerpts as data (protection against prompt injection), a citation format and a size budget.
4. Calls the LLM through `AIService`, which writes a `usage_logs` row whether the call succeeds or fails.
5. Embeds both messages (best effort), for searching the chat history later.
6. Saves both messages in **one transaction**. If the LLM fails, nothing is saved and the user can simply retry.

### Document ingestion

Ingestion runs in this order: normalise text → split into chunks of about 1000 characters with 150 characters of overlap, preferring paragraph and sentence boundaries → embed all chunks → save the document and its chunks in one transaction.

### Embeddings

- **Model:** local `bge-small-en-v1.5` (384 dimensions), run through ONNX on the CPU in a worker thread, so the event loop isn't blocked.
- **Why local:** Groq has no embeddings endpoint, and a local model needs no GPU and no extra API key.
- **Indexes:** HNSW (`vector_cosine_ops`) on `document_chunks.embedding` and `messages.embedding`.

### Groq error mapping

| Groq failure | API response |
|---|---|
| Timeout | 504 `AI_PROVIDER_TIMEOUT` |
| Connection or rate limit | 503 |
| Bad API key | 503 (logged as a configuration error) |
| Other errors | 502 |

Provider error details are written to the logs and never returned to API clients.

## OAuth

OAuth uses the authorization-code flow with **PKCE** and a single-use `state` stored in Redis.

On the callback, the app checks for a matching connection in this order:

1. **The external account is already linked:** log in as its user.
2. **The provider reports a verified email that matches a user:** link to that user and log in.
3. **A verified email that matches no user:** create a user with no password.
4. **No verified email:** reject the sign-in. This prevents account takeover through an unverified email address.

Other rules:

- **Token storage:** provider tokens are encrypted at rest with Fernet.
- **Unlinking:** a user without a password can't unlink their last connection. They must set a password first, through `POST /users/me/password` without a `current_password`.
- **Callback response:** the callback returns a token pair as JSON. A frontend can later wrap this in a redirect.

## Database migrations

| Revision | Contents |
|---|---|
| `707ab9319888` | initial schema |
| `3c5a9e1f2b7d` | `documents` and `document_chunks`, HNSW indexes, nullable `users.hashed_password` (OAuth-only users), unique `(provider, provider_account_id)` |
