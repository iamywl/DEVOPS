package com.devops.ticketing.gateway;

import com.devops.ticketing.common.security.AdmissionToken;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.util.List;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.cloud.gateway.route.Route;
import org.springframework.cloud.gateway.support.ServerWebExchangeUtils;
import org.springframework.core.Ordered;
import org.springframework.core.io.buffer.DataBuffer;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.server.PathContainer;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

/**
 * Pre-validates the queue admission token on {@code POST /api/orders}: HMAC-SHA256 signature, expiry and
 * binding to the {@code eventId} in the request body. Anything else is rejected with 403 before it can reach
 * the order service. A verified token's ticketId is forwarded as {@code X-Ticket-Id} (client-supplied values
 * of that header are always stripped) and exposed to the rate limiter key resolver.
 */
@Component
public class AdmissionTokenFilter implements GlobalFilter, Ordered {
    public static final String TOKEN_HEADER = "X-Admission-Token";
    public static final String TICKET_HEADER = "X-Ticket-Id";
    public static final String TICKET_ATTR = "admission.ticketId";
    private static final String ORDERS_ROUTE = "orders"; // route id in application.yml

    private final String secret;
    private final ObjectMapper mapper;
    private final Clock clock;

    @Autowired
    public AdmissionTokenFilter(GatewayProperties props, ObjectMapper mapper) {
        this(props.admission().hmacSecret(), mapper, Clock.systemUTC());
    }

    AdmissionTokenFilter(String secret, ObjectMapper mapper, Clock clock) {
        this.secret = secret;
        this.mapper = mapper;
        this.clock = clock;
    }

    @Override
    public int getOrder() {
        return -100; // before RequestRateLimiter / CircuitBreaker route filters
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, GatewayFilterChain chain) {
        var request = exchange.getRequest();
        if (!guarded(exchange)) {
            var stripped = request.mutate().headers(h -> h.remove(TICKET_HEADER)).build();
            return chain.filter(exchange.mutate().request(stripped).build());
        }
        String token = request.getHeaders().getFirst(TOKEN_HEADER);
        if (token == null || token.isBlank()) {
            return reject(exchange, "ADMISSION_TOKEN_MISSING");
        }
        return ServerWebExchangeUtils.cacheRequestBody(exchange, cachedRequest -> {
            String eventId;
            try {
                eventId = eventIdFromBody(exchange);
            } catch (IOException | RuntimeException e) {
                return reject(exchange, "ADMISSION_EVENT_BINDING");
            }
            if (eventId == null) return reject(exchange, "ADMISSION_EVENT_BINDING");
            AdmissionToken.Verification v = AdmissionToken.verify(secret, token, eventId, clock);
            if (!v.valid()) return reject(exchange, "ADMISSION_" + v.status());
            var forwarded = cachedRequest.mutate().headers(h -> {
                h.remove(TICKET_HEADER);
                h.set(TICKET_HEADER, v.claims().ticketId());
            }).build();
            var mutated = exchange.mutate().request(forwarded).build();
            mutated.getAttributes().put(TICKET_ATTR, v.claims().ticketId());
            return chain.filter(mutated);
        });
    }

    /**
     * TS-147: decide by what the router will match, not by comparing the raw path string. The route predicate and the order
     * controller ignore path parameters, so an exact string comparison let such spellings skip the token check.
     * Everything that can change state on the orders route is guarded; only reads pass.
     */
    static boolean guarded(ServerWebExchange exchange) {
        HttpMethod method = exchange.getRequest().getMethod();
        if (method == HttpMethod.GET || method == HttpMethod.HEAD || method == HttpMethod.OPTIONS) return false;
        Route route = exchange.getAttribute(ServerWebExchangeUtils.GATEWAY_ROUTE_ATTR);
        if (route != null && ORDERS_ROUTE.equals(route.getId())) return true;
        List<String> segments = exchange.getRequest().getPath().elements().stream()
                .filter(PathContainer.PathSegment.class::isInstance)
                .map(e -> ((PathContainer.PathSegment) e).valueToMatch()) // decoded, without path parameters
                .toList();
        return segments.size() >= 2 && "api".equals(segments.get(0)) && "orders".equals(segments.get(1));
    }

    private String eventIdFromBody(ServerWebExchange exchange) throws IOException {
        DataBuffer buf = exchange.getAttribute(ServerWebExchangeUtils.CACHED_REQUEST_BODY_ATTR);
        if (buf == null) return null;
        byte[] bytes = new byte[buf.readableByteCount()];
        int off = 0;
        try (DataBuffer.ByteBufferIterator it = buf.readableByteBuffers()) { // read-only view: the cached body stays intact
            while (it.hasNext()) {
                ByteBuffer part = it.next().duplicate();
                int n = part.remaining();
                part.get(bytes, off, n);
                off += n;
            }
        }
        JsonNode n = mapper.readTree(bytes);
        JsonNode e = n == null ? null : n.get("eventId");
        return e != null && e.isTextual() ? e.asText() : null;
    }

    private Mono<Void> reject(ServerWebExchange exchange, String code) {
        var res = exchange.getResponse();
        res.setStatusCode(HttpStatus.FORBIDDEN);
        res.getHeaders().setContentType(MediaType.APPLICATION_JSON);
        byte[] body = ("{\"code\":\"" + code + "\",\"message\":\"admission token rejected\"}").getBytes(StandardCharsets.UTF_8);
        return res.writeWith(Mono.just(res.bufferFactory().wrap(body)));
    }
}
