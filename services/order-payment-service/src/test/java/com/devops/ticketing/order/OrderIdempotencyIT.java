package com.devops.ticketing.order;

import static org.assertj.core.api.Assertions.assertThat;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpServer;
import java.math.BigDecimal;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.context.annotation.Primary;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * Zero duplicate charge / zero oversell at the order layer, with a stub inventory HTTP server and real PostgreSQL.
 * Needs Docker: ./gradlew :order-payment-service:integrationTest
 */
@Tag("integration")
@Testcontainers
@SpringBootTest(properties = {"platform.outbox.relay.enabled=false", "spring.kafka.listener.auto-startup=false"})
@Import(OrderIdempotencyIT.TestGateway.class)
class OrderIdempotencyIT {

    @Container
    static final PostgreSQLContainer PG = new PostgreSQLContainer("postgres:17.12-alpine");

    // ---- stub inventory ----------------------------------------------------------------------------------------
    static final AtomicInteger stock = new AtomicInteger();
    static final AtomicInteger reserveCalls = new AtomicInteger();
    static final AtomicBoolean inventoryDown = new AtomicBoolean();
    static volatile int downCode = 500;
    static volatile boolean priceMissing;
    static final Map<String, String> reservations = new ConcurrentHashMap<>();
    /** OK | ERROR_APPLIED (500 but the confirm took effect) | ERROR_NOT_APPLIED (500, nothing happened) | CAPACITY (409 CAPACITY_EXCEEDED) */
    static volatile String confirmMode = "OK";
    static final Map<String, String> holdStatus = new ConcurrentHashMap<>();
    static final ObjectMapper MAPPER = new ObjectMapper();
    static HttpServer server;

    static {
        try {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.setExecutor(Executors.newFixedThreadPool(64));
            server.createContext("/internal/inventory/reservations", ex -> {
                String path = ex.getRequestURI().getPath();
                byte[] in = ex.getRequestBody().readAllBytes();
                int code;
                String body = "{}";
                if (inventoryDown.get()) {
                    code = downCode;
                    if (code == 503) body = "{\"code\":\"DEPENDENCY_UNAVAILABLE\"}";
                } else if (ex.getRequestMethod().equals("GET")) {
                    String st = holdStatus.getOrDefault(path.substring(path.lastIndexOf('/') + 1), "RESERVED");
                    code = 200;
                    body = "{\"reservationId\":\"x\",\"status\":\"" + st + "\"}";
                } else if (path.endsWith("/confirm")) {
                    String id = path.substring(path.indexOf("reservations/") + 13, path.lastIndexOf("/confirm"));
                    switch (confirmMode) {
                        case "ERROR_APPLIED" -> { holdStatus.put(id, "CONFIRMED"); code = 500; }
                        case "ERROR_NOT_APPLIED" -> code = 500;
                        case "UNAVAILABLE_503" -> { code = 503; body = "{\"code\":\"DEPENDENCY_UNAVAILABLE\"}"; }
                        case "CAPACITY" -> { code = 409; body = "{\"code\":\"CAPACITY_EXCEEDED\"}"; }
                        default -> { holdStatus.put(id, "CONFIRMED"); code = 200; }
                    }
                } else {
                    reserveCalls.incrementAndGet();
                    JsonNode n = MAPPER.readTree(in);
                    String orderId = n.get("orderId").asText();
                    int cmp = n.get("amount").decimalValue().compareTo(new BigDecimal("220000").multiply(BigDecimal.valueOf(n.get("quantity").asInt())));
                    if (priceMissing || cmp != 0) {
                        code = 422;
                        body = "{\"code\":\"" + (priceMissing ? "PRICE_NOT_SET" : "PRICE_MISMATCH") + "\"}";
                    } else synchronized (stock) {
                        String existing = reservations.get(orderId);
                        if (existing != null) {
                            code = 200;
                            body = "{\"reservationId\":\"" + existing + "\",\"expiresAt\":\"2099-01-01T00:00:00Z\"}";
                        } else if (stock.get() > 0) {
                            stock.decrementAndGet();
                            String id = UUID.randomUUID().toString();
                            reservations.put(orderId, id);
                            code = 201;
                            body = "{\"reservationId\":\"" + id + "\",\"expiresAt\":\"2099-01-01T00:00:00Z\"}";
                        } else {
                            code = 409;
                        }
                    }
                }
                byte[] out = body.getBytes(StandardCharsets.UTF_8);
                ex.getResponseHeaders().add("Content-Type", "application/json");
                ex.sendResponseHeaders(code, out.length == 0 ? -1 : out.length);
                try (var os = ex.getResponseBody()) { os.write(out); }
            });
            server.start();
        } catch (java.io.IOException e) {
            throw new ExceptionInInitializerError(e);
        }
    }

    @AfterAll
    static void stopServer() {
        server.stop(0);
    }

    // ---- controllable payment gateway -------------------------------------------------------------------------
    static final AtomicBoolean declineAll = new AtomicBoolean();
    static final AtomicInteger charges = new AtomicInteger();
    static final AtomicInteger refunds = new AtomicInteger();
    static volatile Runnable afterCharge = () -> {};
    static volatile Runnable afterRefund = () -> {};
    static final java.util.Set<String> cancelled = ConcurrentHashMap.newKeySet();

    @TestConfiguration
    static class TestGateway {
        @Bean
        @Primary
        PaymentGateway testGateway() {
            Map<String, PaymentGateway.Result> byOrder = new ConcurrentHashMap<>();
            return new PaymentGateway() {
                @Override public Result charge(String orderId, BigDecimal amount) {
                    Result r = byOrder.computeIfAbsent(orderId, id -> {
                        charges.incrementAndGet();
                        return declineAll.get() ? new Result(false, null, "DECLINED_TEST") : new Result(true, "ref-" + id, null);
                    });
                    afterCharge.run();
                    return r;
                }
                @Override public void refund(String orderId) {
                    if (cancelled.add(orderId)) refunds.incrementAndGet(); // provider side: one cancel per order
                    byOrder.put(orderId, new Result(false, null, "CANCELLED_TEST"));
                    afterRefund.run();
                }
            };
        }
    }

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.datasource.url", PG::getJdbcUrl);
        r.add("spring.datasource.username", PG::getUsername);
        r.add("spring.datasource.password", PG::getPassword);
        r.add("orders.inventory.base-url", () -> "http://127.0.0.1:" + server.getAddress().getPort());
    }

    @Autowired OrderService service;
    @Autowired JdbcTemplate jdbc;
    @Autowired AbandonedOrderRecovery recovery;
    @Autowired io.github.resilience4j.circuitbreaker.CircuitBreaker inventoryBreaker;

    @BeforeEach
    void reset() {
        jdbc.execute("TRUNCATE orders, payments, idempotency_keys, outbox");
        inventoryBreaker.reset(); // outage tests deliberately trip the breaker; do not let that leak into the next test
        stock.set(0);
        reserveCalls.set(0);
        charges.set(0);
        inventoryDown.set(false);
        declineAll.set(false);
        reservations.clear();
        holdStatus.clear();
        confirmMode = "OK";
        refunds.set(0);
        afterCharge = () -> {};
        afterRefund = () -> {};
        cancelled.clear();
        priceMissing = false;
    }

    private static OrderRequest req(String user) {
        return new OrderRequest("evt-1001", "VIP", 1, new BigDecimal("220000.00"), "KRW", user);
    }

    @Test
    void twentyConcurrentRequestsWithTheSameKeyExecuteExactlyOnce() throws Exception {
        stock.set(5);
        List<OrderService.Outcome> outcomes = concurrently(20, i -> service.place("same-key-1", req("u1")));
        assertThat(outcomes).allSatisfy(o -> assertThat(o.status()).isEqualTo(201));
        assertThat(outcomes.stream().map(OrderService.Outcome::body).distinct()).hasSize(1);
        assertThat(outcomes.stream().filter(o -> !o.replay())).as("exactly one real execution").hasSize(1);

        assertThat(count("orders")).isEqualTo(1);
        assertThat(count("payments")).as("no duplicate charge").isEqualTo(1);
        assertThat(count("outbox")).as("order.created + order.paid").isEqualTo(2);
        assertThat(reserveCalls.get()).isEqualTo(1);
        assertThat(charges.get()).isEqualTo(1);
        assertThat(stock.get()).isEqualTo(4);
    }

    @Test
    void sameKeyWithDifferentBodyIsRejectedWith422() {
        stock.set(5);
        assertThat(service.place("k-422", req("u1")).status()).isEqualTo(201);
        var other = new OrderRequest("evt-1001", "VIP", 2, new BigDecimal("440000.00"), "KRW", "u1");
        assertThat(service.place("k-422", other).status()).isEqualTo(422);
        assertThat(count("orders")).isEqualTo(1);
    }

    /** TS-135: the claim commits without waiting for the replica, so a failover may drop it; the finished order must still replay. */
    @Test
    void claimLostInAFailover_completionRecreatesIt_andTheRetryReplaysWithoutASecondCharge() {
        stock.set(5);
        afterCharge = () -> jdbc.update("DELETE FROM idempotency_keys WHERE idempotency_key = 'k-lost'");
        assertThat(service.place("k-lost", req("u1")).status()).isEqualTo(201);
        afterCharge = () -> {};

        var retry = service.place("k-lost", req("u1"));
        assertThat(retry.status()).isEqualTo(201);
        assertThat(retry.replay()).isTrue();
        assertThat(charges.get()).isEqualTo(1);
        assertThat(count("orders")).isEqualTo(1);
        assertThat(count("outbox")).isEqualTo(2);
        var other = new OrderRequest("evt-1001", "VIP", 2, new BigDecimal("440000.00"), "KRW", "u1");
        assertThat(service.place("k-lost", other).status()).as("request hash was restored too").isEqualTo(422);
    }

    /** TS-135: only the claim statement may skip the replica wait; the setting must not stick to the pooled connection. */
    @Test
    void asyncCommitOfTheClaimDoesNotLeakIntoTheConnection() {
        jdbc.execute((java.sql.Connection c) -> {
            var one = new JdbcTemplate(new org.springframework.jdbc.datasource.SingleConnectionDataSource(c, true));
            assertThat(new IdempotencyStore(one, null).claim("k-leak", "h").claim()).isEqualTo(IdempotencyStore.Claim.ACQUIRED);
            assertThat(one.queryForObject("SHOW synchronous_commit", String.class)).isEqualTo("on");
            return null;
        });
    }

    /** known-limitations 12: a client-chosen amount is refused before anything is held or charged, and the key stays usable. */
    @Test
    void wrongAmountIsRejectedWithoutChargeOrOrder_andTheKeyCanBeReusedWithTheRightAmount() {
        stock.set(5);
        var cheap = new OrderRequest("evt-1001", "VIP", 1, new BigDecimal("0.01"), "KRW", "u1");
        for (int i = 0; i < 25; i++) { // more than the breaker window: refusals must not open the circuit
            var o = service.place("k-price", cheap);
            assertThat(o.status()).isEqualTo(422);
            assertThat(o.body()).contains("PRICE_MISMATCH");
        }
        assertThat(charges.get()).isZero();
        assertThat(count("orders")).isZero();
        assertThat(count("payments")).isZero();
        assertThat(count("outbox")).isZero();
        assertThat(count("idempotency_keys")).isZero();
        assertThat(stock.get()).isEqualTo(5);

        assertThat(service.place("k-price", req("u1")).status()).isEqualTo(201);
        assertThat(charges.get()).isEqualTo(1);
    }

    @Test
    void itemWithoutPriceIsRefused() {
        stock.set(5);
        priceMissing = true;
        var o = service.place("k-noprice", req("u1"));
        assertThat(o.status()).isEqualTo(422);
        assertThat(o.body()).contains("PRICE_NOT_SET");
        assertThat(charges.get()).isZero();
    }

    @Test
    void hundredThreadsAgainstStock30_exactly30Paid_oversellZero() throws Exception {
        stock.set(30);
        List<OrderService.Outcome> outcomes = concurrently(100, i -> service.place("key-" + i, req("user-" + i)));
        long paid = outcomes.stream().filter(o -> o.status() == 201).count();
        long soldOut = outcomes.stream().filter(o -> o.status() == 409).count();
        assertThat(paid).isEqualTo(30);
        assertThat(soldOut).isEqualTo(70);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM orders WHERE status = 'PAID'", Integer.class)).isEqualTo(30);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM payments WHERE status = 'SUCCEEDED'", Integer.class)).as("one charge per paid order").isEqualTo(30);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM outbox WHERE topic = 'order.paid'", Integer.class)).isEqualTo(30);
        assertThat(stock.get()).isZero();
        assertThat(charges.get()).isEqualTo(30);
    }

    @Test
    void paymentFailureWritesPaymentFailedOutboxAndReplayDoesNotRecharge() {
        stock.set(3);
        declineAll.set(true);
        var first = service.place("k-fail", req("u1"));
        assertThat(first.status()).isEqualTo(402);
        assertThat(jdbc.queryForObject("SELECT status FROM orders", String.class)).isEqualTo("PAYMENT_FAILED");
        assertThat(jdbc.queryForList("SELECT topic FROM outbox ORDER BY id", String.class)).containsExactly("order.created", "payment.failed");

        declineAll.set(false);
        var replay = service.place("k-fail", req("u1"));
        assertThat(replay.status()).isEqualTo(402);
        assertThat(replay.replay()).isTrue();
        assertThat(charges.get()).isEqualTo(1);
    }

    @Test
    void inventoryOutageReturns503AndTheKeyCanBeRetried() {
        stock.set(3);
        inventoryDown.set(true);
        assertThat(service.place("k-down", req("u1")).status()).isEqualTo(503);
        assertThat(count("idempotency_keys")).as("claim released after transient failure").isZero();

        inventoryDown.set(false);
        assertThat(service.place("k-down", req("u1")).status()).isEqualTo(201);
        assertThat(count("orders")).isEqualTo(1);
    }

    /** TS-123: inventory answers 503 DEPENDENCY_UNAVAILABLE (Redis NOREPLICAS) on reserve: no charge, no order row, key reusable. */
    @Test
    void inventory503OnReserveIsTransient_noChargeNoOrder_keyCanBeRetried() {
        stock.set(3);
        inventoryDown.set(true);
        downCode = 503;
        try {
            var o = service.place("k-503", req("u1"));
            assertThat(o.status()).isEqualTo(503);
            assertThat(o.body()).contains("INVENTORY_UNAVAILABLE");
        } finally {
            downCode = 500;
            inventoryDown.set(false);
        }
        assertThat(charges.get()).as("nothing charged before a hold exists").isZero();
        assertThat(count("orders")).isZero();
        assertThat(count("idempotency_keys")).isZero();
        assertThat(service.place("k-503", req("u1")).status()).isEqualTo(201);
        assertThat(charges.get()).isEqualTo(1);
    }

    /** TS-123: confirm refused with 503 after the charge: status says RESERVED (not confirmed) => refund, one payment.failed, no PAID. */
    @Test
    void inventory503OnConfirm_refundsAndEmitsCompensation_neverPaid() {
        stock.set(3);
        confirmMode = "UNAVAILABLE_503";
        var o = service.place("k-503c", req("u1"));
        assertThat(o.status()).isEqualTo(402);
        assertThat(refunds.get()).isEqualTo(1);
        assertThat(charges.get()).isEqualTo(1);
        assertThat(jdbc.queryForObject("SELECT status FROM orders", String.class)).isEqualTo("PAYMENT_FAILED");
        assertThat(jdbc.queryForObject("SELECT status FROM payments", String.class)).isEqualTo("REFUNDED");
        assertThat(jdbc.queryForList("SELECT topic FROM outbox ORDER BY id", String.class)).containsExactly("order.created", "payment.failed");
        // replay with the same key returns the stored outcome: no second charge
        assertThat(service.place("k-503c", req("u1")).replay()).isTrue();
        assertThat(charges.get()).isEqualTo(1);
    }

    // ---- TS-053: uncertain confirm must not leave "refunded but seat sold" ------------------------------------

    @Test
    void lostConfirmResponseButReservationConfirmed_orderStaysPaid_noRefund() {
        stock.set(3);
        confirmMode = "ERROR_APPLIED";
        var o = service.place("k-lost-ok", req("u1"));
        assertThat(o.status()).as("the confirm took effect at inventory, only the answer was lost").isEqualTo(201);
        assertThat(jdbc.queryForObject("SELECT status FROM orders", String.class)).isEqualTo("PAID");
        assertThat(jdbc.queryForObject("SELECT status FROM payments", String.class)).isEqualTo("SUCCEEDED");
        assertThat(refunds.get()).isZero();
        assertThat(jdbc.queryForList("SELECT topic FROM outbox ORDER BY id", String.class)).containsExactly("order.created", "order.paid");
    }

    @Test
    void confirmReallyFailed_refundsMarksPaymentRefundedAndEmitsCompensation() {
        stock.set(3);
        confirmMode = "ERROR_NOT_APPLIED";
        var o = service.place("k-lost-fail", req("u1"));
        assertThat(o.status()).isEqualTo(402);
        assertThat(refunds.get()).isEqualTo(1);
        assertThat(jdbc.queryForObject("SELECT status FROM payments", String.class)).as("money returned => REFUNDED, not FAILED").isEqualTo("REFUNDED");
        assertThat(jdbc.queryForObject("SELECT failure_reason FROM orders", String.class)).isEqualTo("INVENTORY_CONFIRM_FAILED");
        assertThat(jdbc.queryForList("SELECT topic FROM outbox ORDER BY id", String.class)).containsExactly("order.created", "payment.failed");
    }

    @Test
    void capacityRejectionAtInventoryRefundsWithItsOwnReason() {
        stock.set(3);
        confirmMode = "CAPACITY";
        var o = service.place("k-cap", req("u1"));
        assertThat(o.status()).isEqualTo(402);
        assertThat(jdbc.queryForObject("SELECT failure_reason FROM orders", String.class)).isEqualTo("INVENTORY_CAPACITY_EXCEEDED");
        assertThat(jdbc.queryForObject("SELECT status FROM payments", String.class)).isEqualTo("REFUNDED");
        assertThat(refunds.get()).isEqualTo(1);
    }

    @Test
    void paymentDeclineIsFailedNotRefunded() {
        stock.set(3);
        declineAll.set(true);
        service.place("k-decl", req("u1"));
        assertThat(jdbc.queryForObject("SELECT status FROM payments", String.class)).isEqualTo("FAILED");
        assertThat(refunds.get()).isZero();
    }

    // ---- TS-146: a retry must never lose a refund ---------------------------------------------------------------

    /** The process dies here: an Error skips every catch block of the order flow, like a killed pod. */
    static class Crash extends Error {}

    private void crash(String key) {
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.place(key, req("u1"))).isInstanceOf(Crash.class);
        afterCharge = () -> {};
        afterRefund = () -> {};
        jdbc.update("UPDATE idempotency_keys SET locked_at = now() - interval '61 seconds'");
        inventoryBreaker.reset();
    }

    private String one(String sql) { return jdbc.queryForObject(sql, String.class); }

    private List<String> topics() { return jdbc.queryForList("SELECT topic FROM outbox ORDER BY id", String.class); }

    @Test
    void chargedThenCrashed_holdGoneAndSoldOut_theRetryRefunds() {
        stock.set(1);
        afterCharge = () -> { throw new Crash(); };
        crash("k-a");
        reservations.clear();
        stock.set(0);

        assertThat(service.place("k-a", req("u1")).status()).isEqualTo(409);
        assertThat(refunds.get()).isEqualTo(1);
        assertThat(one("SELECT status FROM orders")).isEqualTo("SOLD_OUT");
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDED");
        assertThat(topics()).as("a seat this order may still own is given back").containsExactly("payment.failed");
        assertThat(service.place("k-a", req("u1")).replay()).isTrue();
        assertThat(refunds.get()).isEqualTo(1);
    }

    @Test
    void chargedThenCrashed_seatStillHeld_theRetryCompletesWithoutRefund() {
        stock.set(1);
        afterCharge = () -> { throw new Crash(); };
        crash("k-a2");
        assertThat(service.place("k-a2", req("u1")).status()).isEqualTo(201);
        assertThat(charges.get()).isEqualTo(1);
        assertThat(refunds.get()).isZero();
        assertThat(one("SELECT status FROM payments")).isEqualTo("SUCCEEDED");
    }

    @Test
    void crashedAfterTheRefund_theRetryDoesNotTurnItIntoPaid() {
        stock.set(1);
        confirmMode = "ERROR_NOT_APPLIED";
        afterRefund = () -> { throw new Crash(); };
        crash("k-d");
        assertThat(one("SELECT status FROM payments")).as("decision is durable before the provider is called").isEqualTo("REFUNDING");
        confirmMode = "OK";

        assertThat(service.place("k-d", req("u1")).status()).isEqualTo(402);
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDED");
        assertThat(one("SELECT failure_reason FROM orders")).isEqualTo("INVENTORY_CONFIRM_FAILED");
        assertThat(topics()).as("the hold is given back").containsExactly("order.created", "payment.failed");
        assertThat(refunds.get()).isEqualTo(1);
    }

    @Test
    void crashedWhileRefundingASoldOutOrder_theNextRetryFinishesTheRefund() {
        stock.set(1);
        afterCharge = () -> { throw new Crash(); };
        crash("k-a3");
        reservations.clear();
        stock.set(0);
        afterRefund = () -> { throw new Crash(); };
        crash("k-a3");
        assertThat(service.place("k-a3", req("u1")).status()).isEqualTo(409);
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDED");
    }

    @Test
    void refundCallFails_theKeyStaysBoundToItsBody_andTheRetryFinishesTheRefund() {
        stock.set(1);
        confirmMode = "CAPACITY";
        afterRefund = () -> { throw new IllegalStateException("provider down"); };
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.place("k-r", req("u1"))).hasMessage("provider down");
        afterRefund = () -> {};
        assertThat(service.place("k-r", req("someone-else")).status()).as("another body cannot continue this payment").isEqualTo(422);
        assertThat(service.place("k-r", req("u1")).status()).as("no 60 s wait").isEqualTo(402);
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDED");
    }

    @Test
    void priceChangedAfterTheCharge_theRetryRefundsAndReleasesTheHold() {
        stock.set(1);
        afterCharge = () -> { throw new Crash(); };
        crash("k-p");
        priceMissing = true;
        assertThat(service.place("k-p", req("u1")).status()).isEqualTo(402);
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDED");
        assertThat(topics()).containsExactly("order.created", "payment.failed");
        UUID orderId = OrderService.orderIdFor("k-p");
        assertThat(one("SELECT reservation_id::text FROM orders"))
                .isEqualTo(InventoryClient.reservationIdFor(orderId.toString(), "evt-1001", "VIP"));
    }

    /** The slow first execution finds the order PAID by the one that took over: it must not refund it. */
    @Test
    void takenOverExecutionCannotRefundAPaidOrder() {
        stock.set(1);
        AtomicBoolean first = new AtomicBoolean(true);
        afterCharge = () -> {
            if (!first.compareAndSet(true, false)) return;
            jdbc.update("UPDATE idempotency_keys SET locked_at = now() - interval '61 seconds'");
            assertThat(service.place("k-z", req("u1")).status()).isEqualTo(201);
            confirmMode = "CAPACITY";
        };
        var late = service.place("k-z", req("u1"));
        assertThat(late.status()).isEqualTo(201);
        assertThat(late.replay()).isTrue();
        assertThat(refunds.get()).isZero();
        assertThat(one("SELECT status FROM payments")).isEqualTo("SUCCEEDED");
        assertThat(topics()).containsExactly("order.created", "order.paid");
    }

    /** The mirror case: the other execution is refunding, so the late one must not write PAID. */
    @Test
    void takenOverExecutionCannotMarkARefundingOrderPaid() {
        stock.set(1);
        afterCharge = () -> jdbc.update("UPDATE payments SET status = 'REFUNDING', failure_reason = 'SOLD_OUT'");
        var late = service.place("k-y", req("u1"));
        assertThat(late.status()).isEqualTo(409);
        assertThat(late.body()).contains("REQUEST_IN_PROGRESS");
        assertThat(count("orders")).isZero();
        assertThat(count("outbox")).isZero();
    }

    @Test
    void finishedOrdersAreNotExecutedAgainAfterTheKeyIsPurged() {
        assertThat(service.place("k-b", req("u1")).status()).isEqualTo(409);
        stock.set(5);
        assertThat(service.place("k-c", req("u1")).status()).isEqualTo(201);
        jdbc.update("DELETE FROM idempotency_keys");

        var soldOut = service.place("k-b", req("u1"));
        assertThat(soldOut.status()).isEqualTo(409);
        assertThat(soldOut.replay()).isTrue();
        assertThat(service.place("k-c", req("u1")).status()).isEqualTo(201);
        jdbc.update("DELETE FROM idempotency_keys");
        assertThat(service.place("k-c", req("u2")).status()).isEqualTo(422);
        assertThat(service.place("k-c", req("u1")).status()).isEqualTo(201);
        assertThat(charges.get()).isEqualTo(1);
        assertThat(count("payments")).isEqualTo(1);
        assertThat(count("outbox")).isEqualTo(2);
    }

    /** Rows written before the fix: SOLD_OUT with the payment still INITIATED; the key is there for 24 h, then gone. */
    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.ValueSource(booleans = {false, true})
    void soldOutOrderLeftWithAnOpenPayment_isRefundedWhenTheKeyComesBack(boolean keyPurged) {
        assertThat(service.place("k-old", req("u1")).status()).isEqualTo(409);
        jdbc.update("INSERT INTO payments(order_id, amount, status) VALUES (?, 220000, 'INITIATED')", OrderService.orderIdFor("k-old"));
        if (keyPurged) jdbc.update("DELETE FROM idempotency_keys");
        assertThat(service.place("k-old", req("u1")).status()).isEqualTo(409);
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDED");
        assertThat(refunds.get()).isEqualTo(1);
    }

    /**
     * The first execution was told "sold out" and stalls in its commit; the one that takes over gets a freed seat, pays and
     * confirms it, then loses to SOLD_OUT. Money AND seat must come back.
     */
    @Test
    void confirmedSeatOfTheLosingExecutionIsGivenBack() throws Exception {
        CountDownLatch charged = new CountDownLatch(1);
        CountDownLatch go = new CountDownLatch(1);
        ExecutorService ex = Executors.newFixedThreadPool(2);
        try (var locker = java.sql.DriverManager.getConnection(PG.getJdbcUrl(), PG.getUsername(), PG.getPassword())) {
            locker.setAutoCommit(false);
            locker.createStatement().execute("LOCK TABLE orders IN SHARE MODE"); // blocks INSERT INTO orders only
            Future<OrderService.Outcome> stalled = ex.submit(() -> service.place("k-s", req("u1")));
            long end = System.nanoTime() + 10_000_000_000L;
            while (count("pg_locks WHERE NOT granted") == 0 && System.nanoTime() < end) Thread.sleep(20);
            assertThat(count("pg_locks WHERE NOT granted")).isPositive();
            jdbc.update("UPDATE idempotency_keys SET locked_at = now() - interval '61 seconds'");
            stock.set(1);
            afterCharge = () -> {
                charged.countDown();
                try { go.await(); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            };
            Future<OrderService.Outcome> taker = ex.submit(() -> service.place("k-s", req("u1")));
            assertThat(charged.await(10, java.util.concurrent.TimeUnit.SECONDS)).isTrue();
            locker.rollback();
            assertThat(stalled.get().status()).isEqualTo(409);
            go.countDown();
            assertThat(taker.get().status()).isEqualTo(409);
        } finally {
            go.countDown();
            ex.shutdown();
        }
        assertThat(holdStatus.values()).as("the seat really was confirmed").containsExactly("CONFIRMED");
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDED");
        assertThat(topics()).containsExactly("payment.failed");
        assertThat(one("SELECT payload::json->'payload'->>'reservationId' FROM outbox"))
                .isEqualTo(InventoryClient.reservationIdFor(OrderService.orderIdFor("k-s").toString(), "evt-1001", "VIP"));
    }

    /** Rolling deploy: the previous version's unconditional UPDATE must not turn a refund into a sale. */
    @Test
    void previousVersionCannotOverwriteARefund() {
        stock.set(1);
        confirmMode = "ERROR_NOT_APPLIED";
        afterRefund = () -> { throw new Crash(); };
        crash("k-roll");
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> jdbc.update("UPDATE payments SET status = 'SUCCEEDED', gateway_ref = 'x'"))
                .hasMessageContaining("cannot become SUCCEEDED");
        assertThat(service.place("k-roll", req("u1")).status()).isEqualTo(402);
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> jdbc.update("UPDATE payments SET status = 'FAILED'"))
                .hasMessageContaining("cannot become FAILED");
    }

    // ---- known-limitations 4: the client never retries ---------------------------------------------------------

    private void minutesPass(int minutes) {
        jdbc.update("UPDATE payments SET updated_at = now() - (? * interval '1 minute')", minutes);
        jdbc.update("UPDATE idempotency_keys SET locked_at = now() - (? * interval '1 minute') WHERE status = 'IN_PROGRESS'", minutes);
    }

    @Test
    void customerNeverComesBack_theOrderIsRefundedAndTheSeatReleased() {
        stock.set(1);
        afterCharge = () -> { throw new Crash(); };
        crash("k-gone");
        minutesPass(14);
        recovery.run();
        assertThat(count("orders")).as("too early: the customer may still retry").isZero();

        minutesPass(16);
        recovery.run();
        assertThat(one("SELECT status || ' ' || failure_reason FROM orders")).isEqualTo("PAYMENT_FAILED ORDER_ABANDONED");
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDED");
        assertThat(topics()).containsExactly("order.created", "payment.failed");
        assertThat(one("SELECT payload::json->'payload'->>'reservationId' FROM outbox WHERE topic = 'payment.failed'"))
                .isEqualTo(InventoryClient.reservationIdFor(OrderService.orderIdFor("k-gone").toString(), "evt-1001", "VIP"));
        assertThat(refunds.get()).isEqualTo(1);

        recovery.run();
        assertThat(refunds.get()).isEqualTo(1);
        var late = service.place("k-gone", req("u1"));
        assertThat(late.status()).as("a very late retry sees the refund, it does not buy").isEqualTo(402);
        assertThat(charges.get()).isEqualTo(1);
    }

    @Test
    void recoveryFinishesARefundThatWasInterrupted() {
        stock.set(1);
        confirmMode = "CAPACITY";
        afterRefund = () -> { throw new Crash(); };
        crash("k-half");
        minutesPass(16);
        recovery.run();
        assertThat(one("SELECT status || ' ' || failure_reason FROM payments")).as("the first reason is kept").isEqualTo("REFUNDED INVENTORY_CAPACITY_EXCEEDED");
        assertThat(refunds.get()).isEqualTo(1);
    }

    @Test
    void recoveryLeavesFinishedOrdersAndRunningOnesAlone() {
        stock.set(2);
        assertThat(service.place("k-paid", req("u1")).status()).isEqualTo(201);
        afterCharge = () -> { throw new Crash(); };
        crash("k-busy");
        minutesPass(16);
        jdbc.update("UPDATE idempotency_keys SET locked_at = now() WHERE idempotency_key = 'k-busy'"); // a retry just took it over
        recovery.run();
        assertThat(refunds.get()).isZero();
        assertThat(count("payments WHERE status = 'SUCCEEDED'")).isEqualTo(1);
        assertThat(count("payments WHERE status = 'INITIATED'")).isEqualTo(1);
    }

    @Test
    void refundFailureInRecoveryIsTriedAgainLater_andOneBadRowDoesNotBlockTheOthers() {
        stock.set(2);
        for (String k : List.of("k-bad", "k-ok")) {
            afterCharge = () -> { throw new Crash(); };
            crash(k);
        }
        jdbc.update("UPDATE payments SET request = 'not json' WHERE idempotency_key = 'k-bad'");
        minutesPass(16);
        afterRefund = () -> { throw new IllegalStateException("provider down"); };
        recovery.run();
        assertThat(count("payments WHERE status = 'REFUNDED'")).isZero();
        afterRefund = () -> {};
        recovery.run();
        assertThat(count("payments WHERE status = 'REFUNDED'")).as("waits before the next attempt").isZero();
        minutesPass(16);
        recovery.run();
        assertThat(one("SELECT status FROM payments WHERE idempotency_key = 'k-ok'")).isEqualTo("REFUNDED");
        assertThat(one("SELECT status FROM payments WHERE idempotency_key = 'k-bad'")).isEqualTo("INITIATED");
    }

    /** A row from before V4 has no key, so recovery cannot see it until the client comes back once. */
    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.ValueSource(booleans = {true, false})
    void rowOfThePreviousVersion_becomesRecoverableOnceTheClientRetried(boolean soldOut) {
        stock.set(1);
        afterCharge = () -> { throw new Crash(); };
        crash("k-old-" + soldOut);
        jdbc.update("UPDATE payments SET idempotency_key = NULL, request = NULL");
        if (soldOut) {
            reservations.clear();
            stock.set(0);
        } else {
            confirmMode = "CAPACITY";
        }
        afterRefund = () -> { throw new Crash(); }; // the retry dies too, and the client gives up
        crash("k-old-" + soldOut);
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDING");
        minutesPass(16);
        recovery.run();
        assertThat(one("SELECT status FROM payments")).isEqualTo("REFUNDED");
    }

    @Test
    void clientThatKeepsRetryingIsNotTreatedAsGone() {
        stock.set(1);
        afterCharge = () -> { throw new Crash(); };
        crash("k-alive");
        minutesPass(16);
        inventoryDown.set(true);
        assertThat(service.place("k-alive", req("u1")).status()).isEqualTo(503);
        recovery.run();
        assertThat(refunds.get()).isZero();
        inventoryDown.set(false);
        inventoryBreaker.reset();
        assertThat(service.place("k-alive", req("u1")).status()).isEqualTo(201);
        assertThat(one("SELECT status FROM payments")).isEqualTo("SUCCEEDED");
    }

    @Test
    void keyReusedWithAnotherBody_isNeverRefundedAutomatically() {
        stock.set(1);
        afterCharge = () -> { throw new Crash(); };
        crash("k-mix");
        jdbc.update("UPDATE idempotency_keys SET request_hash = repeat('0', 64)");
        assertThat(service.abandon("k-mix", req("u1"))).isEqualTo(OrderService.Abandoned.MISMATCH);
        assertThat(refunds.get()).isZero();
    }

    @Test
    void recoveryOnSeveralPodsAndARetryAtTheSameTime_refundOnce() throws Exception {
        stock.set(1);
        afterCharge = () -> { throw new Crash(); };
        crash("k-race");
        minutesPass(16);
        concurrently(8, i -> {
            if (i == 0) service.place("k-race", req("u1"));
            else recovery.run();
            return i;
        });
        boolean paid = "PAID".equals(one("SELECT status FROM orders"));
        assertThat(refunds.get()).isEqualTo(paid ? 0 : 1);
        assertThat(one("SELECT status FROM payments")).isEqualTo(paid ? "SUCCEEDED" : "REFUNDED");
        assertThat(count("outbox")).isEqualTo(2);
        assertThat(charges.get()).isEqualTo(1);
    }

    private int count(String table) {
        return jdbc.queryForObject("SELECT count(*) FROM " + table, Integer.class);
    }

    private interface Call<T> { T run(int i) throws Exception; }

    private static <T> List<T> concurrently(int n, Call<T> call) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(n);
        CountDownLatch go = new CountDownLatch(1);
        List<Future<T>> fs = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            final int idx = i;
            fs.add(pool.submit(() -> {
                go.await();
                return call.run(idx);
            }));
        }
        go.countDown();
        List<T> out = new ArrayList<>();
        for (Future<T> f : fs) out.add(f.get());
        pool.shutdown();
        return out;
    }
}
