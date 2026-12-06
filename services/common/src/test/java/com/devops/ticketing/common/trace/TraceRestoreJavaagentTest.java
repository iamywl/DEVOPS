package com.devops.ticketing.common.trace;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.io.File;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;

/**
 * TS-068 reproduction with the REAL OpenTelemetry javaagent (the one in the service images, 2.34.0).
 * Runs only when OTEL_AGENT_JAR points at opentelemetry-javaagent.jar; otherwise skipped (never faked):
 *   OTEL_AGENT_JAR=/path/opentelemetry-javaagent.jar ./gradlew :common:test
 */
class TraceRestoreJavaagentTest {
    @Test
    void withAgentAndAMicrometerTracerTheRestoredTraceIsWhatTheAgentInjects() throws Exception {
        String jar = System.getenv("OTEL_AGENT_JAR");
        assumeTrue(jar != null && new File(jar).isFile(), "OTEL_AGENT_JAR not set");
        String tp = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01";
        ProcessBuilder pb = new ProcessBuilder(System.getProperty("java.home") + "/bin/java", "-javaagent:" + jar,
                "-Dotel.traces.exporter=none", "-Dotel.metrics.exporter=none", "-Dotel.logs.exporter=none",
                "-cp", System.getProperty("java.class.path"), AgentProbeMain.class.getName(), tp);
        pb.redirectErrorStream(true);
        Process p = pb.start();
        String out = new String(p.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        assertThat(p.waitFor()).as(out).isZero();
        String injected = out.lines().filter(l -> l.startsWith("INJECTED=")).findFirst().orElse("");
        assertThat(injected).as(out).startsWith("INJECTED=00-4bf92f3577b34da6a3ce929d0e0e4736-");
    }
}
