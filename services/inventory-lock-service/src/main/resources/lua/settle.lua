-- Marks a hold as CONFIRMED because PostgreSQL proves the sale happened, WITHOUT giving the seat back.
-- Used for a hold whose "confirm" transition was lost in a Redis failover (the ZSET member survived on the new master).
-- KEYS[1]=resv:expiry ; ARGV[1]=ZSET member "id|stockKey|qty" ARGV[2]=resv key prefix ARGV[3]=retention seconds
-- returns 1 settled now | 0 member already gone (confirm/release/sweep got there first)
if redis.call('ZREM', KEYS[1], ARGV[1]) == 1 then
  local id = string.match(ARGV[1], '^([^|]+)|')
  local rk = ARGV[2] .. id
  if redis.call('EXISTS', rk) == 1 then
    redis.call('HSET', rk, 'status', 'CONFIRMED')
    redis.call('EXPIRE', rk, tonumber(ARGV[3]))
  end
  return 1
end
return 0
