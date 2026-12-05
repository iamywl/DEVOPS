-- Cancels a CONFIRMED hold (payment was refunded, or the confirm was rejected by the PostgreSQL capacity guard).
-- KEYS[1]=resv:{id} ; ARGV[1]=restore stock? ('1'|'0') ARGV[2]=new status (CANCELLED | REJECTED)
-- returns {1} cancelled now | {0, status} nothing to do (not CONFIRMED) | {-1} unknown/expired hash
-- restore='0' is used for a capacity rejection: the seat really is sold out, so the (inflated) counter must NOT grow.
if redis.call('EXISTS', KEYS[1]) == 0 then return {-1} end
local st = redis.call('HGET', KEYS[1], 'status')
if st ~= 'CONFIRMED' then return {0, st} end
if ARGV[1] == '1' then
  redis.call('INCRBY', redis.call('HGET', KEYS[1], 'stockKey'), tonumber(redis.call('HGET', KEYS[1], 'qty')))
end
redis.call('HSET', KEYS[1], 'status', ARGV[2])
return {1}
