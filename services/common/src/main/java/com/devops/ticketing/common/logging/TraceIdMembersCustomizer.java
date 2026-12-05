package com.devops.ticketing.common.logging;

import ch.qos.logback.classic.spi.ILoggingEvent;
import java.util.Map;
import org.springframework.boot.json.JsonWriter;
import org.springframework.boot.logging.structured.StructuredLoggingJsonMembersCustomizer;

/**
 * Emits exactly one {@code trace_id} and one {@code span_id} per JSON log line, whichever tracing stack supplied them.
 *
 * <p>Why (TS-061): Micrometer Tracing puts {@code traceId}/{@code spanId} in the MDC while the OTel javaagent puts
 * {@code trace_id}/{@code span_id}. The old config renamed {@code traceId -> trace_id}; when both were present Spring Boot's
 * JSON writer threw {@code IllegalStateException: The name 'trace_id' has already been written} and logback DROPPED the whole
 * log line - on the inventory service that hid every ERROR during the Hikari exhaustion. The four MDC keys are now excluded
 * from the generic MDC pairs ({@code logging.structured.json.exclude}) and re-added here once, agent value first.
 */
public class TraceIdMembersCustomizer implements StructuredLoggingJsonMembersCustomizer<ILoggingEvent> {
    @Override
    public void customize(JsonWriter.Members<ILoggingEvent> members) {
        members.add("tid", e -> first(e.getMDCPropertyMap(), "trace_id", "traceId")).whenHasLength();
        members.add("sid", e -> first(e.getMDCPropertyMap(), "span_id", "spanId")).whenHasLength();
    }

    static String first(Map<String, String> mdc, String a, String b) {
        if (mdc == null) return null;
        String v = mdc.get(a);
        return v != null && !v.isEmpty() ? v : mdc.get(b);
    }
}
