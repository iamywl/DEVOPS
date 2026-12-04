package com.devops.ticketing.queue;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.common.security.AdmissionToken;
import java.time.Clock;
import java.time.Duration;
import java.util.UUID;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.data.redis.connection.RedisStandaloneConfiguration;
import org.springframework.data.redis.connection.lettuce.LettuceConnectionFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

/** Needs Docker: ./gradlew :queue-service:integrationTest */
@Tag("integration")
@Testcontainers
class QueueRedisIT {
    @Container
    static final GenericContainer<?> REDIS = new GenericContainer<>("redis:7.4.12-alpine").withExposedPorts(6379);

    static QueueRepository repo;
    static StringRedisTemplate redis;
    static final String SECRET = "integration-test-secret-0123456789abcdef";

    @BeforeAll
    static void setUp() {
        var cf = new LettuceConnectionFactory(new RedisStandaloneConfiguration(REDIS.getHost(), REDIS.getMappedPort(6379)));
        cf.afterPropertiesSet();
        redis = new StringRedisTemplate(cf);
        redis.afterPropertiesSet();
        repo = new QueueRepository(redis);
    }

    @Test
    void ranksFollowArrivalOrderAndUserReentryKeepsTheTicket() {
        String ev = "evt-order-" + UUID.randomUUID().toString().substring(0, 8);
        var a = repo.enter(ev, UUID.randomUUID().toString(), "alice");
        var b = repo.enter(ev, UUID.randomUUID().toString(), "bob");
        var aAgain = repo.enter(ev, UUID.randomUUID().toString(), "alice");
        assertThat(a.rank()).isEqualTo(1);
        assertThat(b.rank()).isEqualTo(2);
        assertThat(aAgain.ticketId()).isEqualTo(a.ticketId());
        assertThat(aAgain.rank()).isEqualTo(1);
    }

    @Test
    void admissionMovesTopNAndIssuesVerifiableToken() {
        String ev = "evt-admit-" + UUID.randomUUID().toString().substring(0, 8);
        String[] tickets = new String[10];
        for (int i = 0; i < 10; i++) tickets[i] = repo.enter(ev, UUID.randomUUID().toString(), null).ticketId();

        long n = repo.admit(ev, 4, 1000, 3600);
        assertThat(n).isEqualTo(4);
        // second call inside the same tick window is served by "another instance" -> -1, rate does not multiply
        assertThat(repo.admit(ev, 4, 1000, 3600)).isEqualTo(-1);

        var props = new QueueProperties(50, 1000, Duration.ofMinutes(5), SECRET);
        var service = new QueueService(repo, props);
        for (int i = 0; i < 4; i++) {
            var s = service.status(ev, tickets[i]);
            assertThat(s.admitted()).isTrue();
            assertThat(AdmissionToken.verify(SECRET, s.admissionToken(), ev, Clock.systemUTC()).valid()).isTrue();
        }
        var waiting = service.status(ev, tickets[4]);
        assertThat(waiting.admitted()).isFalse();
        assertThat(waiting.rank()).isEqualTo(1); // ranks shift forward after admission
        assertThat(repo.length(ev)).isEqualTo(6);
    }
}
