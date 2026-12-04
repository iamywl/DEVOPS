package com.devops.ticketing.order;

import com.devops.ticketing.common.idempotency.Hashes;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import java.math.BigDecimal;

public record OrderRequest(
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String eventId,
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String sku,
        @Min(1) @Max(10) int quantity,
        @DecimalMin("0.01") @DecimalMax("100000000.00") BigDecimal amount,
        @Pattern(regexp = "[A-Z]{3}") String currency,
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String userId) {

    public String currencyOrDefault() {
        return currency == null ? "KRW" : currency;
    }

    /**
     * Canonical form used for the idempotency request hash: independent of JSON field order, whitespace and
     * numeric formatting (10 == 10.00), so a semantically identical retry hashes identically and any real
     * difference (event, sku, quantity, amount, currency, user) yields a different hash -> HTTP 422.
     */
    public String canonical() {
        return String.join("|", eventId, sku, Integer.toString(quantity), amount.stripTrailingZeros().toPlainString(),
                currencyOrDefault(), userId);
    }

    public String hash() {
        return Hashes.sha256Hex(canonical());
    }
}
