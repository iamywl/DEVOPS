package com.devops.ticketing.queue;

import com.devops.ticketing.common.web.Ids;
import com.fasterxml.jackson.annotation.JsonInclude;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/queue/{eventId}")
public class QueueController {
    public record EnterRequest(String userId) {}

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record StatusResponse(long rank, boolean admitted, String admissionToken) {}

    private final QueueService service;
    private final io.micrometer.core.instrument.Counter entered;

    public QueueController(QueueService service, io.micrometer.core.instrument.MeterRegistry meters) {
        this.service = service;
        this.entered = meters.counter("queue.entered");
    }

    @PostMapping("/enter")
    public QueueService.EnterResult enter(@PathVariable String eventId, @RequestBody(required = false) EnterRequest body) {
        Ids.safe(eventId, "eventId");
        String userId = body == null || body.userId() == null ? null : Ids.safe(body.userId(), "userId");
        entered.increment();
        return service.enter(eventId, userId);
    }

    @GetMapping("/status")
    public StatusResponse status(@PathVariable String eventId, @RequestParam String ticketId) {
        Ids.safe(eventId, "eventId");
        Ids.uuid(ticketId, "ticketId");
        QueueService.Status s = service.status(eventId, ticketId);
        return new StatusResponse(s.rank(), s.admitted(), s.admissionToken());
    }
}
