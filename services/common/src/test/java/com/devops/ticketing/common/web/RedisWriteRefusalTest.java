package com.devops.ticketing.common.web;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class RedisWriteRefusalTest {
    @Test
    void findsRedisRefusalsAnywhereInTheCauseChain() {
        var wrapped = new RuntimeException("Error in execution", new RuntimeException("NOREPLICAS Not enough good replicas to write."));
        assertThat(GlobalExceptionHandler.redisWriteRefusal(wrapped)).isEqualTo("NOREPLICAS");
        assertThat(GlobalExceptionHandler.redisWriteRefusal(new RuntimeException("READONLY You can't write against a read only replica."))).isEqualTo("READONLY");
        assertThat(GlobalExceptionHandler.redisWriteRefusal(new RuntimeException("MASTERDOWN Link with MASTER is down"))).isEqualTo("MASTERDOWN");
    }

    @Test
    void doesNotMistakeOrdinaryBugsForOutages() {
        assertThat(GlobalExceptionHandler.redisWriteRefusal(new NullPointerException())).isNull();
        assertThat(GlobalExceptionHandler.redisWriteRefusal(new IllegalStateException("column READONLYX missing"))).isNull();
        assertThat(GlobalExceptionHandler.redisWriteRefusal(new RuntimeException("boom", new RuntimeException("disk full")))).isNull();
    }
}
