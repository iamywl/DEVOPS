package com.devops.ticketing.catalog;

import com.devops.ticketing.catalog.CatalogModel.EventDetail;
import com.devops.ticketing.catalog.CatalogModel.EventSummary;
import com.devops.ticketing.catalog.cache.CacheAside;
import com.devops.ticketing.common.web.ApiException;
import com.devops.ticketing.common.web.Ids;
import com.fasterxml.jackson.databind.JavaType;
import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/catalog/events")
public class CatalogController {
    private final CacheAside cache;
    private final CatalogRepository repo;
    private final JavaType summaryList;
    private final JavaType detailType;

    public CatalogController(CacheAside cache, CatalogRepository repo, com.fasterxml.jackson.databind.ObjectMapper mapper) {
        this.cache = cache;
        this.repo = repo;
        this.summaryList = cache.listOf(EventSummary.class);
        this.detailType = mapper.constructType(EventDetail.class);
    }

    @GetMapping
    public List<EventSummary> list() {
        return cache.get("catalog:events", summaryList, repo::listEvents);
    }

    @GetMapping("/{eventId}")
    public EventDetail get(@PathVariable String eventId) {
        Ids.safe(eventId, "eventId");
        EventDetail d = cache.get("catalog:event:" + eventId, detailType, () -> repo.findEvent(eventId).orElse(null));
        if (d == null) throw new ApiException(HttpStatus.NOT_FOUND, "EVENT_NOT_FOUND", "event " + eventId + " not found");
        return d;
    }
}
