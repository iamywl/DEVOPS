package com.devops.ticketing.queue;

import com.devops.ticketing.common.security.AdmissionToken;
import com.devops.ticketing.common.web.ApiException;
import java.time.Clock;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;

@Service
public class QueueService {
    public record EnterResult(String ticketId, long rank) {}

    public record Status(long rank, boolean admitted, String admissionToken) {}

    private final QueueRepository repo;
    private final QueueProperties props;
    private final Clock clock = Clock.systemUTC();

    public QueueService(QueueRepository repo, QueueProperties props) {
        this.repo = repo;
        this.props = props;
    }

    public EnterResult enter(String eventId, String userId) {
        QueueRepository.Entry e = repo.enter(eventId, UUID.randomUUID().toString(), userId);
        return new EnterResult(e.ticketId(), e.rank());
    }

    public Status status(String eventId, String ticketId) {
        if (repo.isAdmitted(eventId, ticketId)) {
            return new Status(0, true, AdmissionToken.issue(props.hmacSecret(), eventId, ticketId, props.tokenTtl(), clock));
        }
        long rank = repo.rank(eventId, ticketId)
                .orElseThrow(() -> new ApiException(HttpStatus.NOT_FOUND, "TICKET_NOT_FOUND", "unknown ticket for event"));
        return new Status(rank, false, null);
    }
}
