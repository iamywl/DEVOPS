package com.devops.ticketing.catalog;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;

public final class CatalogModel {
    private CatalogModel() {}

    public record EventSummary(String id, String title, String venue, Instant startsAt, String status) {}

    public record Section(String sku, String name, BigDecimal price, int capacity) {}

    public record Product(String sku, String name, BigDecimal price) {}

    public record EventDetail(String id, String title, String venue, Instant startsAt, String status,
                              String description, List<Section> sections, List<Product> products) {}
}
