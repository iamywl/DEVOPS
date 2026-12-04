package com.devops.ticketing.catalog;

import com.devops.ticketing.catalog.CatalogModel.*;
import java.util.List;
import java.util.Optional;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/** Read-only queries; runs on the read replica pool. */
@Repository
public class CatalogRepository {
    private final JdbcClient jdbc;

    public CatalogRepository(@Qualifier("readJdbc") JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public List<EventSummary> listEvents() {
        return jdbc.sql("SELECT id, title, venue, starts_at, status FROM event ORDER BY starts_at")
                .query((rs, i) -> new EventSummary(rs.getString("id"), rs.getString("title"), rs.getString("venue"),
                        rs.getTimestamp("starts_at").toInstant(), rs.getString("status")))
                .list();
    }

    public Optional<EventDetail> findEvent(String id) {
        List<Section> sections = jdbc.sql("SELECT sku, name, price, capacity FROM seat_section WHERE event_id = :id ORDER BY price DESC")
                .param("id", id)
                .query((rs, i) -> new Section(rs.getString(1), rs.getString(2), rs.getBigDecimal(3), rs.getInt(4)))
                .list();
        List<Product> products = jdbc.sql("SELECT sku, name, price FROM product WHERE event_id = :id ORDER BY sku")
                .param("id", id)
                .query((rs, i) -> new Product(rs.getString(1), rs.getString(2), rs.getBigDecimal(3)))
                .list();
        return jdbc.sql("SELECT id, title, venue, starts_at, status, description FROM event WHERE id = :id")
                .param("id", id)
                .query((rs, i) -> new EventDetail(rs.getString(1), rs.getString(2), rs.getString(3),
                        rs.getTimestamp(4).toInstant(), rs.getString(5), rs.getString(6), sections, products))
                .optional();
    }
}
