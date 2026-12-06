-- Rebuilds the Redis stock counter from the authoritative numbers: total - sold - live holds.
-- KEYS[1]=stock:{e}:{sku} KEYS[2]=resv:expiry
-- ARGV[1]=total (PG) ARGV[2]=sold (PG) ARGV[3]=mode 'force'|'clamp'|'raise' ARGV[4]=expected target (raise only; -1 otherwise)
-- ARGV[5..]=reservation ids that PostgreSQL has as CONFIRMED. Their ZSET member is a hold whose confirm transition a
--   failover lost (the hold is RESERVED again on the new master): the seat is already inside 'sold', so it is NOT a live hold.
--   Counting it twice pushed the counter below the real free seats (E4d run1: 589 sold of 600, TS-101 follow-up 4).
-- live holds = ZSET members "id|stockKey|qty" whose stockKey is KEYS[1] (confirmed holds already left the ZSET and are in 'sold').
-- clamp: only ever LOWERS the counter (or creates a missing key) -> safe to run continuously against a possibly-inflated counter.
-- raise: only ever RAISES, and only when the target equals ARGV[4] (the caller saw the same target on an earlier pass, so
--   no confirm was in flight between its Redis step and its PostgreSQL commit). Never above the target.
-- returns {previous (-1 if none), target, live, raised(0|1)}
local excluded = {}
for i = 5, #ARGV do excluded[ARGV[i]] = true end
local live = 0
for _, member in ipairs(redis.call('ZRANGE', KEYS[2], 0, -1)) do
  local id, sk, q = string.match(member, '^([^|]+)|([^|]+)|(%d+)$')
  if sk == KEYS[1] and not excluded[id] then live = live + tonumber(q) end
end
local target = tonumber(ARGV[1]) - tonumber(ARGV[2]) - live
if target < 0 then target = 0 end
local cur = redis.call('GET', KEYS[1])
local prev = -1
if cur then prev = tonumber(cur) end
local mode = ARGV[3]
local raised = 0
if mode == 'raise' then
  if cur and tonumber(cur) < target and tonumber(ARGV[4]) == target then
    redis.call('SET', KEYS[1], tostring(target))
    raised = 1
  end
elseif mode == 'force' or not cur or tonumber(cur) > target then
  redis.call('SET', KEYS[1], tostring(target))
end
return {prev, target, live, raised}
