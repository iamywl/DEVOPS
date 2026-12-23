package com.devops.ticketing.gateway;

import static org.assertj.core.api.Assertions.assertThat;

import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.AfterAll;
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

/** Framework-upgrade guard: the real gateway context (routes, Redis rate limiter, circuit breaker) proxies a request. */
@Tag("integration")
@Testcontainers
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = "management.server.port=0")
class GatewayBootSmokeIT {
    @Container static final GenericContainer<?> REDIS = new GenericContainer<>("redis:7.4.12-alpine").withExposedPorts(6379);
    static final java.util.List<String> ORDER_HITS = new java.util.concurrent.CopyOnWriteArrayList<>();
    static HttpServer upstream;

    static {
        try {
            upstream = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            upstream.createContext("/", ex -> {
                if (ex.getRequestURI().getRawPath().contains("rders")) ORDER_HITS.add(ex.getRequestMethod() + " " + ex.getRequestURI().getRawPath());
                byte[] out = "{\"hello\":\"catalog\"}".getBytes(StandardCharsets.UTF_8);
                ex.getResponseHeaders().add("Content-Type", "application/json");
                ex.sendResponseHeaders(200, out.length);
                try (var os = ex.getResponseBody()) { os.write(out); }
            });
            upstream.start();
        } catch (java.io.IOException e) {
            throw new ExceptionInInitializerError(e);
        }
    }

    @AfterAll static void stop() { upstream.stop(0); }

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.data.redis.host", REDIS::getHost);
        r.add("spring.data.redis.port", () -> REDIS.getMappedPort(6379));
        r.add("CATALOG_URI", () -> "http://127.0.0.1:" + upstream.getAddress().getPort());
        r.add("ORDER_URI", () -> "http://127.0.0.1:" + upstream.getAddress().getPort());
    }

    @LocalServerPort int port;
    @LocalManagementPort int mgmt;

    @Test
    void proxiesThroughRateLimiterAndCircuitBreaker_andExposesMetrics() throws Exception {
        HttpClient http = HttpClient.newHttpClient();
        var r = http.send(HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/api/catalog/events")).build(), HttpResponse.BodyHandlers.ofString());
        assertThat(r.statusCode()).isEqualTo(200);
        assertThat(r.body()).contains("hello");
        assertThat(r.headers().firstValue("X-RateLimit-Remaining")).as("Redis rate limiter ran").isPresent();

        assertThat(http.send(HttpRequest.newBuilder(URI.create("http://localhost:" + mgmt + "/actuator/health/readiness")).build(), HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(200);
        var prom = http.send(HttpRequest.newBuilder(URI.create("http://localhost:" + mgmt + "/actuator/prometheus")).build(), HttpResponse.BodyHandlers.ofString());
        assertThat(prom.statusCode()).isEqualTo(200);
        assertThat(prom.body()).contains("resilience4j_circuitbreaker", "application=\"edge-gateway\"");
    }

    /** TS-147: through the real route table, no spelling of the orders path may reach the order service without a token. */
    @Test
    void ordersWithoutTokenNeverReachTheOrderService() throws Exception {
        HttpClient http = HttpClient.newHttpClient();
        for (String path : new String[] {"/api/orders", "/api/orders/", "/api/orders;v=1", "/api;x=1/orders", "/api/%6Frders", "/api//orders"}) {
            var r = http.send(HttpRequest.newBuilder(URI.create("http://localhost:" + port + path)).header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString("{\"eventId\":\"evt-1\"}")).build(), HttpResponse.BodyHandlers.ofString());
            assertThat(r.statusCode()).as(path).isBetween(400, 499);
        }
        assertThat(ORDER_HITS).as("requests that reached the order service").isEmpty();

        var get = http.send(HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/api/orders/abc")).build(), HttpResponse.BodyHandlers.ofString());
        assertThat(get.statusCode()).as("reading an order needs no token").isEqualTo(200);
    }
}
