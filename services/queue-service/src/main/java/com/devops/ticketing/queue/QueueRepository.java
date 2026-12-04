package com.devops.ticketing.queue;

import java.util.List;
import java.util.Optional;
import java.util.Set;
import org.springframework.core.io.ClassPathResource;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Repository;

/** Redis access for the waiting room. Key layout follows docs/platform-contract.md. */
@Repository
public class QueueRepository {
    public static final String ACTIVE_EVENTS = "queue:active-events";

    private final StringRedisTemplate redis;
    @SuppressWarnings("rawtypes")
    private final DefaultRedisScript<List> enterScript = script("lua/enter.lua", List.class);
    private final DefaultRedisScript<Long> admitScript = script("lua/admit.lua", Long.class);

    public QueueRepository(StringRedisTemplate redis) {
        this.redis = redis;
    }

    private static <T> DefaultRedisScript<T> script(String path, Class<T> type) {
        DefaultRedisScript<T> s = new DefaultRedisScript<>();
        s.setLocation(new ClassPathResource(path));
        s.setResultType(type);
        return s;
    }

    static String queueKey(String eventId) { return "queue:" + eventId; }
    static String admittedKey(String eventId) { return "queue:" + eventId + ":admitted"; }

    public record Entry(String ticketId, long rank) {}

    /** @param userId optional; when given, re-entering returns the same ticket (no queue jumping by re-entry) */
    @SuppressWarnings("unchecked")
    public Entry enter(String eventId, String ticketId, String userId) {
        List<Object> res = (List<Object>) redis.execute(enterScript,
                List.of(queueKey(eventId), "queue:" + eventId + ":users", ACTIVE_EVENTS, admittedKey(eventId)),
                ticketId, userId == null ? "" : userId, eventId);
        return new Entry((String) res.get(0), ((Number) res.get(1)).longValue());
    }

    public boolean isAdmitted(String eventId, String ticketId) {
        return Boolean.TRUE.equals(redis.opsForSet().isMember(admittedKey(eventId), ticketId));
    }

    /** @return 1-based rank, empty if the ticket is unknown */
    public Optional<Long> rank(String eventId, String ticketId) {
        Long r = redis.opsForZSet().rank(queueKey(eventId), ticketId);
        return Optional.ofNullable(r).map(v -> v + 1);
    }

    public long length(String eventId) {
        Long n = redis.opsForZSet().zCard(queueKey(eventId));
        return n == null ? 0 : n;
    }

    public Set<String> activeEvents() {
        Set<String> s = redis.opsForSet().members(ACTIVE_EVENTS);
        return s == null ? Set.of() : s;
    }

    /** @return number admitted, -1 when another instance served this tick */
    public long admit(String eventId, int count, long tickMs, long admittedTtlSeconds) {
        Long n = redis.execute(admitScript,
                List.of(queueKey(eventId), admittedKey(eventId), "queue:" + eventId + ":admit-tick", ACTIVE_EVENTS),
                Integer.toString(count), Long.toString(Math.max(1, (long) (tickMs * 0.9))),
                Long.toString(admittedTtlSeconds), eventId);
        return n == null ? 0 : n;
    }
}
