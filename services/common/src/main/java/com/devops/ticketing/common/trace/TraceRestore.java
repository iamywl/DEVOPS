package com.devops.ticketing.common.trace;

import io.micrometer.tracing.Span;
import io.micrometer.tracing.TraceContext;
import io.micrometer.tracing.Tracer;

/**
 * Re-enters the trace context stored in an outbox row / event envelope (TS-042). The relay runs on a scheduler thread
 * with no current span, so without this the Kafka producer span (and everything the consumers do after it) starts a
 * brand new trace. Inside the returned scope the current span is a PRODUCER child of the original request span, so
 * whichever tracing stack injects the Kafka {@code traceparent} header (Micrometer observation, or the OTel javaagent
 * which production uses with {@code MANAGEMENT_TRACING_ENABLED=false}) injects the ORIGINAL trace id.
 */
public final class TraceRestore {
    private TraceRestore() {}

    /** Parsed W3C traceparent {@code 00-<32 hex trace>-<16 hex span>-<2 hex flags>} or null if malformed/all-zero. */
    public record Parent(String traceId, String spanId, boolean sampled) {
        public static Parent parse(String traceparent) {
            if (traceparent == null) return null;
            String[] p = traceparent.trim().split("-");
            if (p.length < 4 || p[1].length() != 32 || p[2].length() != 16) return null;
            if (!p[1].matches("[0-9a-f]{32}") || !p[2].matches("[0-9a-f]{16}")) return null;
            if (p[1].equals("0".repeat(32)) || p[2].equals("0".repeat(16))) return null;
            boolean sampled = p[3].length() == 2 && (Integer.parseInt(p[3], 16) & 1) == 1;
            return new Parent(p[1], p[2], sampled);
        }
    }

    /** Closeable scope; {@link #close()} never throws. */
    public interface Scope extends AutoCloseable {
        @Override void close();
        Scope NOOP = () -> { };
    }

    /**
     * @param tracer Micrometer tracer, or null when tracing is delegated to the javaagent
     * @return a scope that must be closed after the Kafka send was handed to the producer
     */
    public static Scope open(Tracer tracer, String traceparent, String spanName) {
        Parent parent = Parent.parse(traceparent);
        if (parent == null) return Scope.NOOP;
        try {
            // With the OTel javaagent the agent owns the Kafka header injection and reads ITS context. A Micrometer span
            // built on the application's own OTel SDK (Boot's bridge stays active even with MANAGEMENT_TRACING_ENABLED=false
            // on Boot 4) never reaches that context, so the restored parent was ignored (TS-068). Use the OTel API,
            // which the agent bridges, whenever the agent is attached.
            if (OtelHolder.AVAILABLE && agentAttached()) return OtelHolder.open(parent, spanName);
            if (tracer != null) return micrometer(tracer, parent, spanName);
            if (OtelHolder.AVAILABLE) return OtelHolder.open(parent, spanName);
        } catch (RuntimeException | LinkageError e) {
            // tracing must never break publishing, but a silent failure is exactly what hid TS-068
            if (FAILURE_LOGGED.compareAndSet(false, true)) {
                org.slf4j.LoggerFactory.getLogger(TraceRestore.class).warn("trace restore failed, publishing without it: {}", e.toString(), e);
            }
        }
        return Scope.NOOP;
    }

    /** Which mechanism {@link #open} will use; logged once at startup because the wrong one fails silently (TS-111). */
    public static String path(Tracer tracer) {
        if (OtelHolder.AVAILABLE && agentAttached()) return "otel-api-via-javaagent";
        if (tracer != null) return "micrometer-tracer";
        if (OtelHolder.AVAILABLE) return "otel-api";
        return "none";
    }

    /** The agent jar is appended to the bootstrap class path, so this class is visible there only when it is attached. */
    public static boolean agentAttached() {
        return AGENT;
    }

    private static final java.util.concurrent.atomic.AtomicBoolean FAILURE_LOGGED = new java.util.concurrent.atomic.AtomicBoolean();
    private static final boolean AGENT = probeAgent();

    private static boolean probeAgent() {
        try {
            Class.forName("io.opentelemetry.javaagent.bootstrap.AgentInitializer", false, null);
            return true;
        } catch (ClassNotFoundException | LinkageError e) {
            return false;
        }
    }

    private static Scope micrometer(Tracer tracer, Parent parent, String name) {
        TraceContext ctx = tracer.traceContextBuilder().traceId(parent.traceId()).spanId(parent.spanId())
                .sampled(parent.sampled()).build();
        Span span = tracer.spanBuilder().setParent(ctx).name(name).kind(Span.Kind.PRODUCER).start();
        Tracer.SpanInScope in = tracer.withSpan(span);
        return () -> {
            try { in.close(); } finally { span.end(); }
        };
    }

    /** Isolated so that a classpath without opentelemetry-api never loads it. */
    private static final class OtelHolder {
        static final boolean AVAILABLE = available();

        private static boolean available() {
            try {
                Class.forName("io.opentelemetry.api.GlobalOpenTelemetry", false, TraceRestore.class.getClassLoader());
                return true;
            } catch (ClassNotFoundException e) {
                return false;
            }
        }

        static Scope open(Parent parent, String name) {
            io.opentelemetry.api.trace.SpanContext remote = io.opentelemetry.api.trace.SpanContext.createFromRemoteParent(
                    parent.traceId(), parent.spanId(),
                    parent.sampled() ? io.opentelemetry.api.trace.TraceFlags.getSampled() : io.opentelemetry.api.trace.TraceFlags.getDefault(),
                    io.opentelemetry.api.trace.TraceState.getDefault());
            // Make the stored remote span CURRENT and let the span builder pick it up implicitly. Passing an explicit parent
            // built from Context.root() was ignored by the javaagent bridge once Spring Boot 4 wraps the OTel ContextStorage
            // (TS-111): the producer span then started a brand-new trace.
            io.opentelemetry.context.Scope remoteScope = io.opentelemetry.api.trace.Span.wrap(remote).makeCurrent();
            io.opentelemetry.api.trace.Span span;
            try {
                span = io.opentelemetry.api.GlobalOpenTelemetry.getTracer("platform-outbox-relay")
                        .spanBuilder(name).setSpanKind(io.opentelemetry.api.trace.SpanKind.PRODUCER).startSpan();
            } catch (RuntimeException | LinkageError e) {
                remoteScope.close();
                throw e;
            }
            io.opentelemetry.context.Scope scope = span.makeCurrent();
            return () -> {
                try { scope.close(); } finally { span.end(); remoteScope.close(); }
            };
        }
    }
}
