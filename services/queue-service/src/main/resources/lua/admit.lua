-- KEYS[1]=queue:{e}  KEYS[2]=queue:{e}:admitted  KEYS[3]=queue:{e}:admit-tick  KEYS[4]=queue:active-events
-- ARGV[1]=count  ARGV[2]=tick PX  ARGV[3]=admitted set ttl seconds  ARGV[4]=eventId
-- Only one instance wins the tick, so the admission rate does not scale with the replica count.
-- returns number admitted, or -1 when another instance already served this tick
if not redis.call('SET', KEYS[3], '1', 'NX', 'PX', ARGV[2]) then
  return -1
end
local popped = redis.call('ZPOPMIN', KEYS[1], ARGV[1])
local n = 0
for i = 1, #popped, 2 do
  redis.call('SADD', KEYS[2], popped[i])
  n = n + 1
end
if n > 0 then redis.call('EXPIRE', KEYS[2], ARGV[3]) end
if redis.call('ZCARD', KEYS[1]) == 0 then redis.call('SREM', KEYS[4], ARGV[4]) end
return n
