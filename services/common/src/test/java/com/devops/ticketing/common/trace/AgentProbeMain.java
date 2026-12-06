package com.devops.ticketing.common.trace;

import io.micrometer.tracing.Tracer;
import io.micrometer.tracing.otel.bridge.OtelCurrentTraceContext;
import io.micrometer.tracing.otel.bridge.OtelTracer;
import io.opentelemetry.api.trace.propagation.W3CTraceContextPropagator;
import io.opentelemetry.context.propagation.ContextPropagators;
import io.opentelemetry.sdk.OpenTelemetrySdk;
import java.util.HashMap;
import java.util.Map;

/** Launched by TraceRestoreJavaagentTest under -javaagent. Prints the traceparent the agent would inject into Kafka. */
public class AgentProbeMain {
    static String injected() {
        Map<String, String> m = new HashMap<>();
        io.opentelemetry.api.GlobalOpenTelemetry.getPropagators().getTextMapPropagator()
                .inject(io.opentelemetry.context.Context.current(), m, Map::put);
        return String.valueOf(m.get("traceparent"));
    }

    public static void main(String[] args) {
        // Same shape as production: a live Micrometer tracer bean on the app's own OTel SDK, AND the agent attached.
        OpenTelemetrySdk otel = OpenTelemetrySdk.builder()
                .setPropagators(ContextPropagators.create(W3CTraceContextPropagator.getInstance())).build();
        Tracer tracer = new OtelTracer(otel.getTracer("t"), new OtelCurrentTraceContext(), e -> { });
        try (TraceRestore.Scope s = TraceRestore.open(tracer, args[0], "outbox publish")) {
            System.out.println("INJECTED=" + injected());
        }
    }
}
