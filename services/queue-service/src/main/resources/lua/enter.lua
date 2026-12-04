-- KEYS[1]=queue:{e} (ZSET)  KEYS[2]=queue:{e}:users (HASH userId->ticketId)
-- KEYS[3]=queue:active-events (SET)  KEYS[4]=queue:{e}:admitted (SET)
-- ARGV[1]=new ticketId  ARGV[2]=userId or ''  ARGV[3]=eventId
-- returns {ticketId, rank}  rank is 1-based; 0 means already admitted
local ticketId = ARGV[1]
if ARGV[2] ~= '' then
  local existing = redis.call('HGET', KEYS[2], ARGV[2])
  if existing then
    ticketId = existing
  else
    redis.call('HSET', KEYS[2], ARGV[2], ticketId)
  end
end
if redis.call('SISMEMBER', KEYS[4], ticketId) == 1 then
  return {ticketId, 0}
end
-- one authoritative clock (Redis TIME, microseconds) so ordering is fair across instances;
-- built as a decimal string to stay exact (a double holds 2^53 > 1.7e15 microseconds)
local t = redis.call('TIME')
local score = t[1] .. string.format('%06d', tonumber(t[2]))
redis.call('ZADD', KEYS[1], 'NX', score, ticketId)
redis.call('SADD', KEYS[3], ARGV[3])
local rank = redis.call('ZRANK', KEYS[1], ticketId)
if not rank then return {ticketId, 0} end
return {ticketId, rank + 1}
