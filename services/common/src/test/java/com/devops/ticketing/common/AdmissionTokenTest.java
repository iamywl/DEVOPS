package com.devops.ticketing.common;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.devops.ticketing.common.security.AdmissionToken;
import com.devops.ticketing.common.security.AdmissionToken.Status;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;

class AdmissionTokenTest {
    private static final String SECRET = "unit-test-secret-0123456789abcdef";
    private final Clock now = Clock.fixed(Instant.parse("2026-12-01T00:00:00Z"), ZoneOffset.UTC);

    @Test
    void roundTrip() {
        String t = AdmissionToken.issue(SECRET, "evt-1", "tkt-1", Duration.ofMinutes(5), now);
        var v = AdmissionToken.verify(SECRET, t, "evt-1", now);
        assertThat(v.valid()).isTrue();
        assertThat(v.claims().ticketId()).isEqualTo("tkt-1");
        assertThat(v.claims().exp()).isEqualTo(now.instant().getEpochSecond() + 300);
    }

    @Test
    void rejectsWrongSecretAndTamperedPayload() {
        String t = AdmissionToken.issue(SECRET, "evt-1", "tkt-1", Duration.ofMinutes(5), now);
        assertThat(AdmissionToken.verify("other-secret", t, "evt-1", now).status()).isEqualTo(Status.BAD_SIGNATURE);
        String forged = AdmissionToken.issue("attacker", "evt-2", "tkt-1", Duration.ofMinutes(5), now);
        String spliced = forged.substring(0, forged.indexOf('.')) + t.substring(t.indexOf('.'));
        assertThat(AdmissionToken.verify(SECRET, spliced, null, now).status()).isEqualTo(Status.BAD_SIGNATURE);
    }

    @Test
    void rejectsExpiredAndEventMismatch() {
        String t = AdmissionToken.issue(SECRET, "evt-1", "tkt-1", Duration.ofSeconds(10), now);
        Clock later = Clock.offset(now, Duration.ofSeconds(10));
        assertThat(AdmissionToken.verify(SECRET, t, "evt-1", later).status()).isEqualTo(Status.EXPIRED);
        assertThat(AdmissionToken.verify(SECRET, t, "evt-9", now).status()).isEqualTo(Status.EVENT_MISMATCH);
    }

    @Test
    void rejectsMalformed() {
        for (String bad : new String[] {null, "", "abc", "a.b.c", ".sig", "payload.", "!!!.???"}) {
            assertThat(AdmissionToken.verify(SECRET, bad, null, now).valid()).as(String.valueOf(bad)).isFalse();
        }
    }

    @Test
    void refusesToIssueWithInjectionCharacters() {
        assertThatThrownBy(() -> AdmissionToken.issue(SECRET, "e\",\"x\":\"", "t", 1L))
                .isInstanceOf(IllegalArgumentException.class);
    }
}
