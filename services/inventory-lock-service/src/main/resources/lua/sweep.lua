-- Reclaims the given expired holds. KEYS[1]=resv:expiry ; ARGV[1]=resv key prefix ("resv:") ; ARGV[2..]=ZSET members "id|stockKey|qty"
-- The caller passes exactly the members it has already checked against PostgreSQL (sold ones were settled instead), so a hold
-- that shows up later is never restored blind - it waits for the next tick's check (TS-110: settle/sweep race).
-- ZREM gates each restore, so concurrent sweepers / releases can never restore the same hold twice.
-- returns list of reservation ids restored
local restored = {}
for i = 2, #ARGV do
  local member = ARGV[i]
  if redis.call('ZREM', KEYS[1], member) == 1 then
    local id, stockKey, qty = string.match(member, '^([^|]+)|([^|]+)|(%d+)$')
    if id then
      redis.call('INCRBY', stockKey, tonumber(qty))
      local rk = ARGV[1] .. id
      if redis.call('EXISTS', rk) == 1 then redis.call('HSET', rk, 'status', 'EXPIRED') end
      restored[#restored + 1] = id
    end
  end
end
return restored
