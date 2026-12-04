package com.devops.ticketing.gateway;

import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Target of the CircuitBreaker {@code fallbackUri}: a fast, explicit 503 instead of piling up on a sick upstream. */
@RestController
public class FallbackController {
    @RequestMapping("/fallback/{service}")
    public ResponseEntity<Map<String, String>> fallback(@PathVariable String service) {
        return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                .header("Retry-After", "5")
                .body(Map.of("code", "UPSTREAM_UNAVAILABLE", "service", service,
                        "message", service + " is temporarily unavailable, please retry"));
    }
}
