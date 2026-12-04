package com.devops.ticketing.common.web;

import java.util.UUID;
import java.util.regex.Pattern;

/** Input validation for identifiers that end up in Redis keys / token claims. */
public final class Ids {
    private static final Pattern SAFE = Pattern.compile("[A-Za-z0-9_-]{1,64}");

    private Ids() {}

    public static String safe(String value, String name) {
        if (value == null || !SAFE.matcher(value).matches()) {
            throw new IllegalArgumentException(name + " must match [A-Za-z0-9_-]{1,64}");
        }
        return value;
    }

    public static UUID uuid(String value, String name) {
        try {
            return UUID.fromString(value);
        } catch (RuntimeException e) {
            throw new IllegalArgumentException(name + " must be a UUID");
        }
    }
}
