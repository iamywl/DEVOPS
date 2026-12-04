package com.devops.ticketing.gateway;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "gateway")
public record GatewayProperties(boolean trustForwardedFor, Admission admission) {
    public record Admission(String hmacSecret) {}
}
