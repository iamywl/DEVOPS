package com.devops.ticketing.common;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.common.event.EventEnvelope;
import com.devops.ticketing.common.kafka.RetryDlqSupport;
import com.devops.ticketing.common.event.Topics;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;

class RetryDlqSupportTest {
    private final Set<String> retry = Topics.WITH_RETRY_DLQ;

    @Test
    void routesMainToRetryThenDlq() {
        assertThat(RetryDlqSupport.destination("order.paid", retry, Set.of())).isEqualTo("order.paid.retry");
        assertThat(RetryDlqSupport.destination("order.paid.retry", retry, Set.of())).isEqualTo("order.paid.dlq");
        assertThat(RetryDlqSupport.destination("order.paid.dlq", retry, Set.of())).isNull();
    }

    @Test
    void topicsWithoutContractRetryAreDroppedUnlessDlqOnly() {
        assertThat(RetryDlqSupport.destination("order.created", retry, Set.of())).isNull();
        assertThat(RetryDlqSupport.destination("order.created", retry, Set.of("order.created"))).isEqualTo("order.created.dlq");
    }

    @Test
    void envelopeRoundTrip() {
        var e = EventEnvelope.of("OrderPaid", "o-1", "00-" + "a".repeat(32) + "-" + "b".repeat(16) + "-01", Map.of("amount", 10));
        var back = EventEnvelope.fromJson(e.toJson());
        assertThat(back).isEqualTo(e);
        assertThat(back.payload().get("amount").asInt()).isEqualTo(10);
    }
}
