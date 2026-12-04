-- Atomic check-and-decrement + reservation hold. Stock can never go negative.
-- KEYS[1]=stock:{e}:{sku}  KEYS[2]=resv:{id}  KEYS[3]=resv:expiry (ZSET of holds, score=expiresAt ms)
-- ARGV: 1=qty 2=holdTtlSec 3=hashGraceSec 4=reservationId 5=eventId 6=sku 7=orderId
-- returns {code, expiresAtMs}
--   1 reserved | 2 idempotent replay (same reservation already held/confirmed) | 0 insufficient stock
--  -1 stock key not loaded | -2 reservation id exists but was released/expired
local qty = tonumber(ARGV[1])
if redis.call('EXISTS', KEYS[2]) == 1 then
  local st = redis.call('HGET', KEYS[2], 'status')
  local exp = tonumber(redis.call('HGET', KEYS[2], 'expiresAt'))
  if st == 'RESERVED' or st == 'CONFIRMED' then return {2, exp} end
  return {-2, exp}
end
local cur = redis.call('GET', KEYS[1])
if not cur then return {-1, 0} end
if tonumber(cur) < qty then return {0, 0} end
redis.call('DECRBY', KEYS[1], qty)
local t = redis.call('TIME')
local expiresAt = t[1] * 1000 + math.floor(t[2] / 1000) + tonumber(ARGV[2]) * 1000
-- the ZSET member is self-describing (id|stockKey|qty) so the sweeper can restore stock even if the hash is gone
local member = ARGV[4] .. '|' .. KEYS[1] .. '|' .. ARGV[1]
redis.call('HSET', KEYS[2], 'status', 'RESERVED', 'eventId', ARGV[5], 'sku', ARGV[6], 'orderId', ARGV[7],
  'qty', ARGV[1], 'expiresAt', string.format('%d', expiresAt), 'member', member, 'stockKey', KEYS[1])
redis.call('EXPIRE', KEYS[2], tonumber(ARGV[2]) + tonumber(ARGV[3]))
redis.call('ZADD', KEYS[3], string.format('%d', expiresAt), member)
return {1, expiresAt}
