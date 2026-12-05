package com.devops.ticketing.common.warmup;

import io.micrometer.core.instrument.MeterRegistry;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.boot.autoconfigure.AutoConfiguration;
import org.springframework.boot.autoconfigure.condition.ConditionalOnMissingBean;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.core.env.Environment;

@AutoConfiguration
@ConditionalOnWebApplication(type = ConditionalOnWebApplication.Type.SERVLET)
@ConditionalOnProperty(prefix = "platform.warmup", name = "enabled", havingValue = "true")
@EnableConfigurationProperties(WarmupProperties.class)
public class WarmupAutoConfiguration {
    @Bean
    @ConditionalOnMissingBean
    StartupWarmup.Requester loopbackRequester(Environment env) {
        HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).build();
        return (path, timeout) -> {
            // local.server.port is the real bound port (also when server.port=0); management runs on a different port.
            String port = env.getProperty("local.server.port", env.getProperty("server.port", "8080"));
            HttpRequest req = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                    .timeout(timeout).GET().build();
            return client.send(req, HttpResponse.BodyHandlers.discarding()).statusCode();
        };
    }

    @Bean
    StartupWarmup startupWarmup(WarmupProperties props, StartupWarmup.Requester requester, ObjectProvider<MeterRegistry> registry) {
        return new StartupWarmup(props, requester, registry.getIfAvailable());
    }
}
