-- Reclaims expired holds. KEYS[1]=resv:expiry ; ARGV[1]=batch limit ARGV[2]=resv key prefix ("resv:")
-- ZREM gates each restore, so concurrent sweepers / releases can never restore the same hold twice.
-- returns list of reservation ids restored
local t = redis.call('TIME')
local nowMs = t[1] * 1000 + math.floor(t[2] / 1000)
local due = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', nowMs, 'LIMIT', 0, tonumber(ARGV[1]))
local restored = {}
for _, member in ipairs(due) do
  if redis.call('ZREM', KEYS[1], member) == 1 then
    local id, stockKey, qty = string.match(member, '^([^|]+)|([^|]+)|(%d+)$')
    if id then
      redis.call('INCRBY', stockKey, tonumber(qty))
      local rk = ARGV[2] .. id
      if redis.call('EXISTS', rk) == 1 then redis.call('HSET', rk, 'status', 'EXPIRED') end
      restored[#restored + 1] = id
    end
  end
end
return restored
