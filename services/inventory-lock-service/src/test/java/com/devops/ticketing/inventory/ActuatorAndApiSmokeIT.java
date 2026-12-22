package com.devops.ticketing.inventory;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalManagementPort;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/** Framework-upgrade guard: real HTTP on both ports (app + management), JSON shapes, Prometheus and probes. */
@Tag("integration")
@Testcontainers
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.kafka.listener.auto-startup=false", "platform.outbox.relay.enabled=false", "management.server.port=0"})
class ActuatorAndApiSmokeIT {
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
    @LocalManagementPort int mgmt;
    final HttpClient http = HttpClient.newHttpClient();

    private HttpResponse<String> send(HttpRequest r) throws Exception {
        return http.send(r, HttpResponse.BodyHandlers.ofString());
    }

    private HttpRequest.Builder app(String path) { return HttpRequest.newBuilder(URI.create("http://localhost:" + port + path)); }

    @Test
    void probesPrometheusAndJsonApiWork() throws Exception {
        assertThat(send(HttpRequest.newBuilder(URI.create("http://localhost:" + mgmt + "/actuator/health/liveness")).build()).statusCode()).isEqualTo(200);
        assertThat(send(HttpRequest.newBuilder(URI.create("http://localhost:" + mgmt + "/actuator/health/readiness")).build()).statusCode()).isEqualTo(200);

        String load = "{\"eventId\":\"smoke\",\"sku\":\"VIP\",\"quantity\":3,\"unitPrice\":220000.00}";
        var r = send(app("/internal/inventory/stock").header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString(load)).build());
        assertThat(r.statusCode()).isEqualTo(200);
        assertThat(r.body()).contains("\"available\":3");

        String cheap = "{\"eventId\":\"smoke\",\"sku\":\"VIP\",\"quantity\":1,\"orderId\":\"o-cheap\",\"amount\":0.01,\"currency\":\"KRW\"}";
        r = send(app("/internal/inventory/reservations").header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString(cheap)).build());
        assertThat(r.statusCode()).isEqualTo(422);
        assertThat(r.body()).contains("PRICE_MISMATCH");

        String resv = "{\"eventId\":\"smoke\",\"sku\":\"VIP\",\"quantity\":1,\"orderId\":\"o-smoke\"}";
        r = send(app("/internal/inventory/reservations").header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString(resv)).build());
        assertThat(r.statusCode()).isEqualTo(201);
        String id = r.body().replaceAll(".*\"reservationId\":\"([^\"]+)\".*", "$1");
        assertThat(r.body()).contains("\"expiresAt\"");

        r = send(app("/internal/inventory/reservations/" + id).GET().build());
        assertThat(r.statusCode()).isEqualTo(200);
        assertThat(r.body()).contains("\"status\":\"RESERVED\"");
        assertThat(send(app("/internal/inventory/reservations/" + id + "/confirm").POST(HttpRequest.BodyPublishers.noBody()).build()).statusCode()).isEqualTo(200);
        assertThat(send(app("/internal/inventory/reservations/not-a-uuid").GET().build()).statusCode()).isEqualTo(400);

        var prom = send(HttpRequest.newBuilder(URI.create("http://localhost:" + mgmt + "/actuator/prometheus")).build());
        assertThat(prom.statusCode()).isEqualTo(200);
        assertThat(prom.body()).contains("hikaricp_connections_active", "http_server_requests_seconds", "inventory_confirm_total", "application=\"inventory-lock-service\"");
    }
}
