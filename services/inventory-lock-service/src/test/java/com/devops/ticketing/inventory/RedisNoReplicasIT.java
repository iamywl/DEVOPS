package com.devops.ticketing.inventory;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * TS-123 follow-up: with {@code min-replicas-to-write 1} and ZERO replicas a real Redis master answers every write
 * with {@code -NOREPLICAS Not enough good replicas to write.} The service must report that as 503
 * DEPENDENCY_UNAVAILABLE (retryable), never as a 500 INTERNAL_ERROR, on the Lua path (reserve) and on the Redisson
 * lock path (confirm / release). Real Redis responses, no mocks; the guard is switched on with CONFIG SET after the
 * test data is written (a master without replicas would refuse the setup writes otherwise).
 */
@Tag("integration")
@Testcontainers
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.kafka.listener.auto-startup=false", "platform.outbox.relay.enabled=false", "inventory.sweep-interval-ms=3600000"})
class RedisNoReplicasIT {
    @Container static final GenericContainer<?> REDIS = new GenericContainer<>("redis:7.4.12-alpine").withExposedPorts(6379);
    @Container static final PostgreSQLContainer PG = new PostgreSQLContainer("postgres:17.12-alpine");

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.data.redis.host", REDIS::getHost);
        r.add("spring.data.redis.port", () -> REDIS.getMappedPort(6379));
        r.add("spring.datasource.url", PG::getJdbcUrl);
        r.add("spring.datasource.username", PG::getUsername);
        r.add("spring.datasource.password", PG::getPassword);
    }

    @LocalServerPort int port;
    final HttpClient http = HttpClient.newHttpClient();

    private HttpResponse<String> post(String path, String json) throws Exception {
        return http.send(HttpRequest.newBuilder(URI.create("http://localhost:" + port + path)).header("Content-Type", "application/json")
                .POST(json == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofString(json)).build(),
                HttpResponse.BodyHandlers.ofString());
    }

    private HttpResponse<String> delete(String path) throws Exception {
        return http.send(HttpRequest.newBuilder(URI.create("http://localhost:" + port + path)).DELETE().build(), HttpResponse.BodyHandlers.ofString());
    }

    private void redisCli(String... args) throws Exception {
        String[] cmd = new String[args.length + 2];
        cmd[0] = "redis-cli";
        cmd[1] = "config";
        System.arraycopy(args, 0, cmd, 2, args.length);
        var res = REDIS.execInContainer(cmd);
        assertThat(res.getStdout()).contains("OK");
    }

    private static String resv(String order) {
        return "{\"eventId\":\"noreplicas\",\"sku\":\"VIP\",\"quantity\":1,\"orderId\":\"" + order + "\"}";
    }

    private static String idOf(HttpResponse<String> r) {
        return r.body().replaceAll(".*\"reservationId\":\"([^\"]+)\".*", "$1");
    }

    @Test
    void writesRefusedWithNoreplicasAre503DependencyUnavailable_notInternalError() throws Exception {
        assertThat(post("/internal/inventory/stock", "{\"eventId\":\"noreplicas\",\"sku\":\"VIP\",\"quantity\":10}").statusCode()).isEqualTo(200);
        var held1 = post("/internal/inventory/reservations", resv("o-confirm"));
        var held2 = post("/internal/inventory/reservations", resv("o-release"));
        assertThat(held1.statusCode()).isEqualTo(201);
        assertThat(held2.statusCode()).isEqualTo(201);

        redisCli("set", "min-replicas-to-write", "1");   // no replica is attached: every write is now refused with NOREPLICAS
        try {
            var reserve = post("/internal/inventory/reservations", resv("o-new"));
            assertThat(reserve.statusCode()).as("reserve (Lua): %s", reserve.body()).isEqualTo(503);
            assertThat(reserve.body()).contains("DEPENDENCY_UNAVAILABLE");

            var confirm = post("/internal/inventory/reservations/" + idOf(held1) + "/confirm", null);
            assertThat(confirm.statusCode()).as("confirm (lock): %s", confirm.body()).isEqualTo(503);
            assertThat(confirm.body()).contains("DEPENDENCY_UNAVAILABLE");

            var release = delete("/internal/inventory/reservations/" + idOf(held2));
            assertThat(release.statusCode()).as("release (lock): %s", release.body()).isEqualTo(503);
            assertThat(release.body()).contains("DEPENDENCY_UNAVAILABLE");
        } finally {
            redisCli("set", "min-replicas-to-write", "0");
        }

        // after the guard is lifted the same calls work again and nothing was half-applied
        assertThat(post("/internal/inventory/reservations/" + idOf(held1) + "/confirm", null).statusCode()).isEqualTo(200);
        assertThat(delete("/internal/inventory/reservations/" + idOf(held2)).statusCode()).isEqualTo(204);
        assertThat(post("/internal/inventory/reservations", resv("o-new")).statusCode()).isEqualTo(201);
    }
}
