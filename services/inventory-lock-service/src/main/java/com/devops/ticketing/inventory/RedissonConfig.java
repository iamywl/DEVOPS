package com.devops.ticketing.inventory;

import java.util.List;
import org.redisson.Redisson;
import org.redisson.api.RedissonClient;
import org.redisson.config.Config;
import org.springframework.boot.data.redis.autoconfigure.DataRedisProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.util.StringUtils;

/** Redisson client built from the same spring.data.redis.* properties (standalone locally, Sentinel in k8s). */
@Configuration
class RedissonConfig {

    @Bean(destroyMethod = "shutdown")
    RedissonClient redisson(DataRedisProperties p) {
        Config config = new Config();
        // Redisson 3.52 follows every lock acquire/unlock on a replicated (Sentinel) deployment with `WAITAOF 1 <replicas> <slavesSyncTimeout>`
        // (default 1000 ms). Against our Redis (appendfsync everysec, 2 replicas) that blocks ~1 s per lock operation, i.e. 2-5 s per
        // confirm/release, which exceeds the order service's inventory read timeout -> retries -> intermittent 503 -> the order is
        // refunded (observed on dev, TS-018). checkLockSyncedSlaves=false alone only suppresses the "no slave synced" exception
        // (verified: WAITAOF is still sent), so the wait itself is cut to 10 ms. The lock only serialises concurrent confirm/release
        // of ONE reservation; both are idempotent and guarded by Lua + PG, so replica/AOF-synced locks buy nothing here.
        config.setCheckLockSyncedSlaves(false);
        config.setSlavesSyncTimeout(10);
        String password = StringUtils.hasText(p.getPassword()) ? p.getPassword() : null;
        DataRedisProperties.Sentinel s = p.getSentinel();
        if (s != null && s.getNodes() != null && !s.getNodes().isEmpty()) {
            List<String> nodes = s.getNodes().stream().map(n -> n.contains("://") ? n : "redis://" + n).toList();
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
