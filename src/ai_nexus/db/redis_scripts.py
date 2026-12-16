"""Lua scripts executed atomically inside Redis.

Redis runs a Lua script as one indivisible operation: no other command from
any other client can run between the script's steps. We use this to make
refresh-token rotation safe when two requests present the same token at the
same time.
"""

# Atomically rotate a refresh token.
#
# KEYS[1] = refresh:{sha256(old_token)}       session being presented
# KEYS[2] = refresh:{sha256(new_token)}       session to create
# KEYS[3] = refresh_family:{family_id}         revocation marker for the family
#
# ARGV[1] = expected family_id (from the session the service read beforehand)
# ARGV[2] = new session JSON (RefreshSession.model_dump_json())
# ARGV[3] = TTL in seconds for the new session
# ARGV[4] = TTL in seconds for the family revocation marker
#
# Returns one status string:
#   "rotated"  old token consumed, new token stored
#   "invalid"  old token unknown, expired, or does not match the family
#   "revoked"  the family was already revoked (reuse earlier, or logout)
#   "reused"   old token was already consumed -> family now revoked
#   "conflict" new key already exists (should never happen; nothing changed)
#
# Every check happens before any write, because Redis does NOT roll back
# a script's earlier writes if a later step fails.
ROTATE_REFRESH_TOKEN_LUA = """
local old_raw = redis.call('GET', KEYS[1])
if not old_raw then
    return 'invalid'
end

if redis.call('EXISTS', KEYS[3]) == 1 then
    return 'revoked'
end

local old = cjson.decode(old_raw)

if old['family_id'] ~= ARGV[1] then
    return 'invalid'
end

if old['status'] == 'consumed' then
    redis.call('SET', KEYS[3], 'revoked', 'EX', tonumber(ARGV[4]))
    return 'reused'
end

if old['status'] ~= 'active' then
    return 'invalid'
end

if redis.call('EXISTS', KEYS[2]) == 1 then
    return 'conflict'
end

old['status'] = 'consumed'
redis.call('SET', KEYS[1], cjson.encode(old), 'KEEPTTL')
redis.call('SET', KEYS[2], ARGV[2], 'EX', tonumber(ARGV[3]))

return 'rotated'
"""


# Fixed-window rate limiting counter.
#
# KEYS[1] = ratelimit:{scope}:{identity}
# ARGV[1] = window length in seconds
#
# Returns {count, ttl}: how many requests were made in the current window
# (including this one) and how many seconds until the window resets.
#
# INCR and EXPIRE must happen together: if the process crashed between them in
# plain Python, the key could live forever and block the user permanently.
RATE_LIMIT_LUA = """
local count = redis.call('INCR', KEYS[1])
local ttl = redis.call('TTL', KEYS[1])

if ttl < 0 then
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
    ttl = tonumber(ARGV[1])
end

return {count, ttl}
"""
