-- KEYS[1]=resv:{id}  KEYS[2]=resv:expiry ; ARGV[1]=retention seconds for the confirmed hash
-- returns {1} confirmed | {2} already confirmed (idempotent) | {0, reason} not confirmable | {-1} unknown/expired hash
if redis.call('EXISTS', KEYS[1]) == 0 then return {-1} end
local st = redis.call('HGET', KEYS[1], 'status')
if st == 'CONFIRMED' then return {2} end
if st ~= 'RESERVED' then return {0, st} end
local t = redis.call('TIME')
local nowMs = t[1] * 1000 + math.floor(t[2] / 1000)
if nowMs >= tonumber(redis.call('HGET', KEYS[1], 'expiresAt')) then return {0, 'EXPIRED'} end
-- ZREM succeeding == "this caller owns the hold"; release/sweep use the same primitive, so exactly one transition wins
if redis.call('ZREM', KEYS[2], redis.call('HGET', KEYS[1], 'member')) == 1 then
  redis.call('HSET', KEYS[1], 'status', 'CONFIRMED')
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
  return {1}
end
return {0, 'NOT_HELD'}
