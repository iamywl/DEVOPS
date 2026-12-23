package com.devops.ticketing.gateway;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.common.security.AdmissionToken;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.http.HttpStatus;
import org.springframework.mock.http.server.reactive.MockServerHttpRequest;
import org.springframework.mock.web.server.MockServerWebExchange;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

class AdmissionTokenFilterTest {
    private static final String SECRET = "unit-test-secret-0123456789abcdef";
    private final Clock clock = Clock.fixed(Instant.parse("2026-12-01T00:00:00Z"), ZoneOffset.UTC);
    private final AdmissionTokenFilter filter = new AdmissionTokenFilter(SECRET, new ObjectMapper(), clock);

    private record Result(MockServerWebExchange exchange, AtomicReference<ServerWebExchange> forwarded) {}

    private Result call(MockServerHttpRequest.BaseBuilder<?> b, String body) {
        MockServerHttpRequest req = body == null ? b.build()
                : ((MockServerHttpRequest.BodyBuilder) b).contentType(org.springframework.http.MediaType.APPLICATION_JSON).body(body);
        MockServerWebExchange ex = MockServerWebExchange.from(req);
        AtomicReference<ServerWebExchange> seen = new AtomicReference<>();
        GatewayFilterChain chain = e -> {
            seen.set(e);
            return Mono.empty();
        };
        filter.filter(ex, chain).block();
        return new Result(ex, seen);
    }

    private String token(String eventId, Duration ttl) {
        return AdmissionToken.issue(SECRET, eventId, "ticket-1", ttl, clock);
    }

    @Test
    void validTokenBoundToBodyEventIsForwardedWithTicketHeader() {
        var r = call(MockServerHttpRequest.post("/api/orders").header("X-Admission-Token", token("evt-1", Duration.ofMinutes(5)))
                .header("X-Ticket-Id", "spoofed"), "{\"eventId\":\"evt-1\",\"sku\":\"VIP\"}");
        assertThat(r.forwarded().get()).as("chain invoked").isNotNull();
        assertThat(r.forwarded().get().getRequest().getHeaders().getFirst("X-Ticket-Id")).isEqualTo("ticket-1");
    }

    @Test
    void missingTokenIs403() {
        var r = call(MockServerHttpRequest.post("/api/orders"), "{\"eventId\":\"evt-1\"}");
        assertThat(r.exchange().getResponse().getStatusCode()).isEqualTo(HttpStatus.FORBIDDEN);
        assertThat(r.forwarded().get()).isNull();
    }

    @Test
    void everySpellingTheRouterAcceptsNeedsAToken() { // TS-147
        for (String path : new String[] {"/api/orders", "/api/orders/", "/api/orders;v=1", "/api;x=1/orders", "/api/%6Frders", "/api//orders"}) {
            var r = call(MockServerHttpRequest.method(org.springframework.http.HttpMethod.POST, java.net.URI.create(path)), "{\"eventId\":\"evt-1\"}");
            assertThat(r.exchange().getResponse().getStatusCode()).as(path).isEqualTo(HttpStatus.FORBIDDEN);
            assertThat(r.forwarded().get()).as(path).isNull();
        }
    }

    @Test
    void readingAnOrderNeedsNoToken() {
        var r = call(MockServerHttpRequest.get("/api/orders/3f0c"), null);
        assertThat(r.forwarded().get()).isNotNull();
    }

    @Test
    void tokenBoundToAnotherEventIs403() {
        var r = call(MockServerHttpRequest.post("/api/orders").header("X-Admission-Token", token("evt-2", Duration.ofMinutes(5))),
                "{\"eventId\":\"evt-1\"}");
        assertThat(r.exchange().getResponse().getStatusCode()).isEqualTo(HttpStatus.FORBIDDEN);
        assertThat(r.forwarded().get()).isNull();
    }

    @Test
    void expiredTokenIs403() {
        var r = call(MockServerHttpRequest.post("/api/orders").header("X-Admission-Token", token("evt-1", Duration.ofSeconds(-1))),
                "{\"eventId\":\"evt-1\"}");
        assertThat(r.exchange().getResponse().getStatusCode()).isEqualTo(HttpStatus.FORBIDDEN);
    }

    @Test
    void forgedSignatureIs403() {
        String forged = AdmissionToken.issue("attacker-secret-0123456789abcdef0123", "evt-1", "ticket-1", Duration.ofMinutes(5), clock);
        var r = call(MockServerHttpRequest.post("/api/orders").header("X-Admission-Token", forged), "{\"eventId\":\"evt-1\"}");
        assertThat(r.exchange().getResponse().getStatusCode()).isEqualTo(HttpStatus.FORBIDDEN);
    }

    @Test
    void bodyWithoutEventIdOrGarbageIs403() {
        for (String body : new String[] {"{}", "not json", "{\"eventId\":42}"}) {
            var r = call(MockServerHttpRequest.post("/api/orders").header("X-Admission-Token", token("evt-1", Duration.ofMinutes(5))), body);
            assertThat(r.exchange().getResponse().getStatusCode()).as(body).isEqualTo(HttpStatus.FORBIDDEN);
        }
    }

    @Test
    void otherRoutesPassThroughButClientTicketHeaderIsStripped() {
        var r = call(MockServerHttpRequest.get("/api/catalog/events").header("X-Ticket-Id", "spoofed"), null);
        assertThat(r.forwarded().get()).isNotNull();
        assertThat(r.forwarded().get().getRequest().getHeaders().containsHeader("X-Ticket-Id")).isFalse();
    }

    @Test
    void getOrderDoesNotRequireAdmissionToken() {
        var r = call(MockServerHttpRequest.get("/api/orders/123"), null);
        assertThat(r.forwarded().get()).isNotNull();
    }
}
