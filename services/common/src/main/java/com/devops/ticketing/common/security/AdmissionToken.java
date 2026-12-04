package com.devops.ticketing.common.security;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.Clock;
import java.util.Base64;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * Queue admission token shared by queue-service (issuer) and edge-gateway (verifier).
 *
 * <pre>
 *   token = base64url(payloadJson) + "." + base64url(HMAC-SHA256(secret, base64url(payloadJson)))
 *   payloadJson = {"eventId":"..","ticketId":"..","exp":<epoch seconds>}
 * </pre>
 * The signature covers the encoded payload (no re-serialisation ambiguity). Verification is constant-time.
 */
public final class AdmissionToken {

    public enum Status { VALID, MALFORMED, BAD_SIGNATURE, EXPIRED, EVENT_MISMATCH }

    public record Claims(String eventId, String ticketId, long exp) {}

    public record Verification(Status status, Claims claims) {
        public boolean valid() { return status == Status.VALID; }
    }

    private static final Base64.Encoder B64 = Base64.getUrlEncoder().withoutPadding();
    private static final Base64.Decoder B64D = Base64.getUrlDecoder();
    private static final String ALG = "HmacSHA256";

    private AdmissionToken() {}

    public static String issue(String secret, String eventId, String ticketId, long expEpochSeconds) {
        requireSafe(eventId, "eventId");
        requireSafe(ticketId, "ticketId");
        String json = "{\"eventId\":\"" + eventId + "\",\"ticketId\":\"" + ticketId + "\",\"exp\":" + expEpochSeconds + "}";
        String payload = B64.encodeToString(json.getBytes(StandardCharsets.UTF_8));
        return payload + "." + B64.encodeToString(hmac(secret, payload));
    }

    public static String issue(String secret, String eventId, String ticketId, java.time.Duration ttl, Clock clock) {
        return issue(secret, eventId, ticketId, clock.instant().plus(ttl).getEpochSecond());
    }

    /**
     * @param expectedEventId if non-null the token must be bound to this event
     */
    public static Verification verify(String secret, String token, String expectedEventId, Clock clock) {
        if (token == null) return new Verification(Status.MALFORMED, null);
        int dot = token.indexOf('.');
        if (dot <= 0 || dot == token.length() - 1 || token.indexOf('.', dot + 1) >= 0) {
            return new Verification(Status.MALFORMED, null);
        }
        String payloadB64 = token.substring(0, dot);
        byte[] givenSig;
        byte[] json;
        try {
            givenSig = B64D.decode(token.substring(dot + 1));
            json = B64D.decode(payloadB64);
        } catch (IllegalArgumentException e) {
            return new Verification(Status.MALFORMED, null);
        }
        // signature first: never parse attacker-controlled payload before authenticating it
        if (!MessageDigest.isEqual(hmac(secret, payloadB64), givenSig)) {
            return new Verification(Status.BAD_SIGNATURE, null);
        }
        Claims claims = parse(new String(json, StandardCharsets.UTF_8));
        if (claims == null) return new Verification(Status.MALFORMED, null);
        if (clock.instant().getEpochSecond() >= claims.exp()) return new Verification(Status.EXPIRED, claims);
        if (expectedEventId != null && !expectedEventId.equals(claims.eventId())) {
            return new Verification(Status.EVENT_MISMATCH, claims);
        }
        return new Verification(Status.VALID, claims);
    }

    private static Claims parse(String json) {
        // minimal parser for the fixed format we issue; the payload is already authenticated
        try {
            String eventId = field(json, "eventId");
            String ticketId = field(json, "ticketId");
            int i = json.indexOf("\"exp\":");
            if (eventId == null || ticketId == null || i < 0) return null;
            int s = i + 6;
            int e = s;
            while (e < json.length() && Character.isDigit(json.charAt(e))) e++;
            return new Claims(eventId, ticketId, Long.parseLong(json.substring(s, e)));
        } catch (RuntimeException ex) {
            return null;
        }
    }

    private static String field(String json, String name) {
        String key = "\"" + name + "\":\"";
        int s = json.indexOf(key);
        if (s < 0) return null;
        s += key.length();
        int e = json.indexOf('"', s);
        return e < 0 ? null : json.substring(s, e);
    }

    private static void requireSafe(String v, String name) {
        if (v == null || v.isEmpty() || !v.matches("[A-Za-z0-9._:-]{1,128}")) {
            throw new IllegalArgumentException(name + " has illegal characters");
        }
    }

    private static byte[] hmac(String secret, String data) {
        try {
            Mac mac = Mac.getInstance(ALG);
            mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), ALG));
            return mac.doFinal(data.getBytes(StandardCharsets.UTF_8));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }
}
