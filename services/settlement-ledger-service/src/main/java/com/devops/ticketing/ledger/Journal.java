package com.devops.ticketing.ledger;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.List;

/**
 * Pure double-entry model. For a paid order of amount A and fee rate r:
 * <pre>
 *   D 1100 PG clearing receivable   A
 *     C 4000 Ticket sales revenue       A - fee
 *     C 4100 Platform fee revenue       fee           fee = round(A * r, 2, HALF_UP)
 * </pre>
 * The revenue leg is computed as A - fee (not A * (1 - r)), so debit == credit holds exactly for every amount.
 */
public record Journal(String orderId, BigDecimal total, List<Line> lines) {

    public enum Direction { D, C }

    public record Line(String account, Direction direction, BigDecimal amount) {}

    public static final String RECEIVABLE = "1100";
    public static final String SALES = "4000";
    public static final String FEE = "4100";

    public static Journal forPaidOrder(String orderId, BigDecimal amount, BigDecimal feeRate) {
        BigDecimal total = amount.setScale(2, RoundingMode.UNNECESSARY);
        if (total.signum() <= 0) throw new IllegalArgumentException("amount must be positive");
        BigDecimal fee = total.multiply(feeRate).setScale(2, RoundingMode.HALF_UP);
        BigDecimal sales = total.subtract(fee);
        List<Line> lines = new ArrayList<>(3);
        lines.add(new Line(RECEIVABLE, Direction.D, total));
        if (sales.signum() > 0) lines.add(new Line(SALES, Direction.C, sales));
        if (fee.signum() > 0) lines.add(new Line(FEE, Direction.C, fee));
        Journal j = new Journal(orderId, total, List.copyOf(lines));
        j.assertBalanced();
        return j;
    }

    public BigDecimal debit() {
        return sum(Direction.D);
    }

    public BigDecimal credit() {
        return sum(Direction.C);
    }

    private BigDecimal sum(Direction d) {
        return lines.stream().filter(l -> l.direction() == d).map(Line::amount).reduce(BigDecimal.ZERO, BigDecimal::add);
    }

    /** Application-level guard; the database re-checks at COMMIT with a deferred constraint trigger. */
    public void assertBalanced() {
        if (lines.size() < 2 || debit().compareTo(credit()) != 0 || debit().compareTo(total) != 0) {
            throw new IllegalStateException("unbalanced journal for order " + orderId + ": D=" + debit() + " C=" + credit());
        }
    }
}
