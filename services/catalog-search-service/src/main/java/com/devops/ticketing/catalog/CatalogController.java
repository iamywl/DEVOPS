package com.devops.ticketing.catalog;

import com.devops.ticketing.catalog.cache.CacheAside;
import com.devops.ticketing.common.web.ApiException;
import com.devops.ticketing.common.web.Ids;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/catalog/events")
public class CatalogController {
    private final CacheAside cache;
    private final CatalogRepository repo;

    public CatalogController(CacheAside cache, CatalogRepository repo) {
        this.cache = cache;
        this.repo = repo;
    }

    /** Body is the pre-serialized JSON of List&lt;EventSummary&gt; (same shape as before; no per-request re-serialization). */
    @GetMapping
    public ResponseEntity<byte[]> list() {
        return json(cache.getJson("catalog:events", repo::listEvents).body());
    }

    /** Body is the pre-serialized JSON of EventDetail; negative cache entry -> 404 EVENT_NOT_FOUND. */
    @GetMapping("/{eventId}")
    public ResponseEntity<byte[]> get(@PathVariable String eventId) {
        Ids.safe(eventId, "eventId");
        byte[] body = cache.getJson("catalog:event:" + eventId, () -> repo.findEvent(eventId).orElse(null)).body();
        if (body == null) throw new ApiException(HttpStatus.NOT_FOUND, "EVENT_NOT_FOUND", "event " + eventId + " not found");
        return json(body);
    }

    private static ResponseEntity<byte[]> json(byte[] body) {
        return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(body);
    }
}
