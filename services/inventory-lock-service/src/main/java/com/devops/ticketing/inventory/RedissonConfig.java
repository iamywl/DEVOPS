package com.devops.ticketing.inventory;

import java.util.List;
import org.redisson.Redisson;
import org.redisson.api.RedissonClient;
import org.redisson.config.Config;
import org.springframework.boot.autoconfigure.data.redis.RedisProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.util.StringUtils;

/** Redisson client built from the same spring.data.redis.* properties (standalone locally, Sentinel in k8s). */
@Configuration
class RedissonConfig {

    @Bean(destroyMethod = "shutdown")
    RedissonClient redisson(RedisProperties p) {
        Config config = new Config();
        String password = StringUtils.hasText(p.getPassword()) ? p.getPassword() : null;
        RedisProperties.Sentinel s = p.getSentinel();
        if (s != null && s.getNodes() != null && !s.getNodes().isEmpty()) {
            List<String> nodes = s.getNodes().stream().map(n -> n.startsWith("redis") ? n : "redis://" + n).toList();
            var sc = config.useSentinelServers()
                    .setMasterName(s.getMaster())
                    .addSentinelAddress(nodes.toArray(String[]::new))
                    .setPassword(password)
                    .setCheckSentinelsList(false)
                    .setConnectTimeout(2000)
                    .setTimeout(2000);
            if (StringUtils.hasText(s.getPassword())) sc.setSentinelPassword(s.getPassword());
        } else {
            config.useSingleServer()
                    .setAddress("redis://" + p.getHost() + ":" + p.getPort())
                    .setPassword(password)
                    .setConnectionPoolSize(16)
                    .setConnectionMinimumIdleSize(2)
                    .setConnectTimeout(2000)
                    .setTimeout(2000);
        }
        return Redisson.create(config);
    }
}
