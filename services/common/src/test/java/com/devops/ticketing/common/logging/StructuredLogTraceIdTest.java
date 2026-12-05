package com.devops.ticketing.common.logging;

import static org.assertj.core.api.Assertions.assertThat;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.annotation.Configuration;

/**
 * TS-061 regression: with BOTH MDC key styles present (Micrometer traceId + OTel agent trace_id) the production JSON
 * log format used to throw "The name 'trace_id' has already been written" and logback dropped the whole line.
 * Uses the real platform-common.yml logging config.
 */
class StructuredLogTraceIdTest {
    @Configuration static class Cfg {}

    @Test
    void everyLineIsWrittenExactlyOnceWithOneTraceIdForEveryMdcCombination() throws Exception {
        PrintStream original = System.out;
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        System.setOut(new PrintStream(buf, true, StandardCharsets.UTF_8));
        try (var ctx = new SpringApplicationBuilder(Cfg.class).web(WebApplicationType.NONE)
                .properties("spring.config.import=classpath:platform-common.yml", "spring.application.name=svc").run()) {
            var log = LoggerFactory.getLogger("repro");
            MDC.put("traceId", "micro-trace"); MDC.put("spanId", "micro-span");
            log.info("L1 micrometer only");
            MDC.put("trace_id", "agent-trace"); MDC.put("span_id", "agent-span");
            log.info("L2 both");
            log.error("L3 both with exception", new RuntimeException("boom"));
            MDC.clear();
            MDC.put("trace_id", "agent-trace"); MDC.put("span_id", "agent-span");
            log.info("L4 agent only");
            MDC.clear();
            log.info("L5 none");
        } finally {
            MDC.clear();
            System.setOut(original);
        }
        String out = buf.toString(StandardCharsets.UTF_8);
        assertThat(out).as("logback must not report a failed append").doesNotContain("has already been written");
        ObjectMapper om = new ObjectMapper();
        JsonNode l1 = line(om, out, "L1"), l2 = line(om, out, "L2"), l3 = line(om, out, "L3"), l4 = line(om, out, "L4"), l5 = line(om, out, "L5");
        assertThat(l1.path("trace_id").asText()).isEqualTo("micro-trace");
        assertThat(l1.path("span_id").asText()).isEqualTo("micro-span");
        assertThat(l2.path("trace_id").asText()).as("agent value wins").isEqualTo("agent-trace");
        assertThat(l3.path("trace_id").asText()).isEqualTo("agent-trace");
        assertThat(l3.has("stack_trace")).isTrue();
        assertThat(l4.path("span_id").asText()).isEqualTo("agent-span");
        assertThat(l5.has("trace_id")).as("no context, no field").isFalse();
        assertThat(l1.has("traceId")).isFalse();
    }

    private static JsonNode line(ObjectMapper om, String out, String marker) throws Exception {
        for (String l : out.split("\n")) {
            if (l.startsWith("{") && l.contains("\"message\":\"" + marker)) return om.readTree(l);
        }
        throw new AssertionError("log line " + marker + " missing; output was:\n" + out);
    }
}
