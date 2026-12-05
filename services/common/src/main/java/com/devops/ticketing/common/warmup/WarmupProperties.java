package com.devops.ticketing.common.warmup;

import java.time.Duration;
import java.util.List;
import org.springframework.boot.context.properties.ConfigurationProperties;

/** platform.warmup.* : self warm-up before the pod reports readiness (JIT, connection pools, caches). */
@ConfigurationProperties("platform.warmup")
public class WarmupProperties {
    /** Off by default; a service opts in with platform.warmup.enabled=true. */
    private boolean enabled = false;
    /** Total loopback requests to send. */
    private int requests = 30;
    /** Parallel callers (a single caller would not exercise the pools). */
    private int concurrency = 4;
    /** Hard stop for the whole warm-up; readiness flips to UP after this even if requests failed. */
    private Duration maxDuration = Duration.ofSeconds(20);
    private Duration requestTimeout = Duration.ofSeconds(3);
    /** GET paths on the application port, used round-robin. */
    private List<String> paths = List.of();

    public boolean isEnabled() { return enabled; }
    public void setEnabled(boolean enabled) { this.enabled = enabled; }
    public int getRequests() { return requests; }
    public void setRequests(int requests) { this.requests = requests; }
    public int getConcurrency() { return concurrency; }
    public void setConcurrency(int concurrency) { this.concurrency = concurrency; }
    public Duration getMaxDuration() { return maxDuration; }
    public void setMaxDuration(Duration maxDuration) { this.maxDuration = maxDuration; }
    public Duration getRequestTimeout() { return requestTimeout; }
    public void setRequestTimeout(Duration requestTimeout) { this.requestTimeout = requestTimeout; }
    public List<String> getPaths() { return paths; }
    public void setPaths(List<String> paths) { this.paths = paths; }
}
