-- Idempotent stock restore. KEYS[1]=resv:{id}  KEYS[2]=resv:expiry ; ARGV[1]=new status (RELEASED)
-- returns {1} restored now | {0, status} nothing to do (already released/expired/confirmed) | {-1} unknown/expired hash
if redis.call('EXISTS', KEYS[1]) == 0 then return {-1} end
local st = redis.call('HGET', KEYS[1], 'status')
if redis.call('ZREM', KEYS[2], redis.call('HGET', KEYS[1], 'member')) == 1 then
  redis.call('INCRBY', redis.call('HGET', KEYS[1], 'stockKey'), tonumber(redis.call('HGET', KEYS[1], 'qty')))
  redis.call('HSET', KEYS[1], 'status', ARGV[1])
  return {1}
end
return {0, st}
