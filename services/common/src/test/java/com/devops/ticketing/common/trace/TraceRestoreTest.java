package com.devops.ticketing.common.trace;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class TraceRestoreTest {
    static final String TP = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01";

    @Test
    void parsesValidTraceparent() {
        var p = TraceRestore.Parent.parse(TP);
        assertThat(p.traceId()).isEqualTo("4bf92f3577b34da6a3ce929d0e0e4736");
        assertThat(p.spanId()).isEqualTo("00f067aa0ba902b7");
        assertThat(p.sampled()).isTrue();
        assertThat(TraceRestore.Parent.parse("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-00").sampled()).isFalse();
    }

    @Test
    void rejectsMalformedOrZeroTraceparents() {
        assertThat(TraceRestore.Parent.parse(null)).isNull();
        assertThat(TraceRestore.Parent.parse("garbage")).isNull();
        assertThat(TraceRestore.Parent.parse("00-" + "0".repeat(32) + "-00f067aa0ba902b7-01")).isNull();
        assertThat(TraceRestore.Parent.parse("00-4bf92f3577b34da6a3ce929d0e0e4736-" + "0".repeat(16) + "-01")).isNull();
        assertThat(TraceRestore.Parent.parse("00-XYZ92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01")).isNull();
    }

    @Test
    void javaagentPathRestoresTheOriginalTraceIdAsCurrentContext() {
        // No Micrometer tracer (production runs the OTel javaagent): the OTel API path must make the original trace current.
        try (TraceRestore.Scope scope = TraceRestore.open(null, TP, "outbox publish test")) {
            assertThat(io.opentelemetry.api.trace.Span.current().getSpanContext().getTraceId())
                    .isEqualTo("4bf92f3577b34da6a3ce929d0e0e4736");
        }
        assertThat(io.opentelemetry.api.trace.Span.current().getSpanContext().isValid()).as("scope closed").isFalse();
    }

    @Test
    void invalidTraceparentIsANoop() {
        try (TraceRestore.Scope scope = TraceRestore.open(null, "nope", "x")) {
            assertThat(scope).isSameAs(TraceRestore.Scope.NOOP);
        }
    }
}
