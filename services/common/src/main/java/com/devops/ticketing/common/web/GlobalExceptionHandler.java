package com.devops.ticketing.common.web;

import java.net.URI;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ProblemDetail;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

/**
 * RFC 7807 problem+json error surface with a stable machine-readable {@code code} property.
 * Standard Spring MVC exceptions (400/404/405/415...) are handled by the base class.
 */
@RestControllerAdvice
public class GlobalExceptionHandler extends ResponseEntityExceptionHandler {
    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    @ExceptionHandler(ApiException.class)
    ResponseEntity<ProblemDetail> api(ApiException e) {
        return problem(e.status(), e.code(), e.getMessage());
    }

    @ExceptionHandler({IllegalArgumentException.class, MethodArgumentTypeMismatchException.class,
            jakarta.validation.ConstraintViolationException.class})
    ResponseEntity<ProblemDetail> badRequest(Exception e) {
        return problem(HttpStatus.BAD_REQUEST, "BAD_REQUEST", e.getMessage());
    }

    /** Redis/DB unreachable or timing out: tell clients to retry instead of reporting a bug. */
    @ExceptionHandler({org.springframework.dao.DataAccessResourceFailureException.class,
            org.springframework.dao.QueryTimeoutException.class, org.springframework.dao.TransientDataAccessException.class})
    ResponseEntity<ProblemDetail> dependencyDown(Exception e) {
        log.warn("dependency unavailable: {}", e.toString());
        return problem(HttpStatus.SERVICE_UNAVAILABLE, "DEPENDENCY_UNAVAILABLE", "a backing service is temporarily unavailable");
    }

    /**
     * Redis refuses writes but is reachable: {@code NOREPLICAS} (min-replicas-to-write not satisfied), {@code READONLY}
     * (writing to a demoted master/replica during failover), {@code MASTERDOWN}, {@code LOADING}. Lettuce wraps these in
     * RedisSystemException and Redisson in its own RedisException, none of which are DataAccessResourceFailure/Transient,
     * so they used to surface as 500 INTERNAL_ERROR (TS-123). They are retryable dependency outages: answer 503.
     */
    static final java.util.List<String> REDIS_WRITE_REFUSED = java.util.List.of("NOREPLICAS", "READONLY", "MASTERDOWN", "LOADING");

    static String redisWriteRefusal(Throwable e) {
        int depth = 0;
        for (Throwable t = e; t != null && depth < 10; t = t.getCause() == t ? null : t.getCause(), depth++) {
            String m = t.getMessage();
            if (m == null) continue;
            for (String marker : REDIS_WRITE_REFUSED) {
                if (m.contains(marker + " ") || m.endsWith(marker)) return marker;
            }
        }
        return null;
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<ProblemDetail> unexpected(Exception e) {
        String refusal = redisWriteRefusal(e);
        if (refusal != null) {
            log.warn("redis refused the write ({}): {}", refusal, e.getClass().getSimpleName());
            return problem(HttpStatus.SERVICE_UNAVAILABLE, "DEPENDENCY_UNAVAILABLE", "a backing service is temporarily unavailable");
        }
        log.error("unhandled error", e);
        return problem(HttpStatus.INTERNAL_SERVER_ERROR, "INTERNAL_ERROR", "unexpected error");
    }

    private static ResponseEntity<ProblemDetail> problem(HttpStatus status, String code, String detail) {
        ProblemDetail pd = ProblemDetail.forStatusAndDetail(status, detail);
        pd.setType(URI.create("urn:ticketing:error:" + code.toLowerCase()));
        pd.setProperty("code", code);
        return ResponseEntity.status(status).contentType(MediaType.APPLICATION_PROBLEM_JSON).body(pd);
    }
}
