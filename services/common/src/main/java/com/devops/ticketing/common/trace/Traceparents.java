package com.devops.ticketing.common.trace;

import io.micrometer.tracing.Span;
import io.micrometer.tracing.Tracer;

/** Builds a W3C {@code traceparent} from the current Micrometer span (stored in the event envelope / outbox row). */
public final class Traceparents {
    private Traceparents() {}

    public static String current(Tracer tracer) {
        if (tracer == null) return null;
        Span span = tracer.currentSpan();
        if (span == null) return null;
        String traceId = span.context().traceId();
        String spanId = span.context().spanId();
        if (traceId == null || spanId == null || traceId.isEmpty()) return null;
        String padded = "0".repeat(Math.max(0, 32 - traceId.length())) + traceId;
        Boolean sampled = span.context().sampled();
        return "00-" + padded + "-" + spanId + "-" + (Boolean.FALSE.equals(sampled) ? "00" : "01");
    }

    /** Extracts the 32-hex trace id from a traceparent, or null. */
    public static String traceId(String traceparent) {
        if (traceparent == null) return null;
        String[] p = traceparent.split("-");
        return p.length >= 4 ? p[1] : null;
    }
}
