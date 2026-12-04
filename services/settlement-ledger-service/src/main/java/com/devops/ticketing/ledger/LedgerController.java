package com.devops.ticketing.ledger;

import java.time.LocalDate;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class LedgerController {
    private final ReconciliationService service;

    public LedgerController(ReconciliationService service) {
        this.service = service;
    }

    /** Read path (replica). */
    @GetMapping("/api/ledger/reconciliation")
    public ReconciliationService.Report reconciliation(@RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date) {
        return service.report(date);
    }

    /** Internal trigger: runs on the primary and persists the run. */
    @PostMapping("/internal/ledger/reconcile")
    public ReconciliationService.Report reconcile(@RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date) {
        return service.reconcileAndStore(date);
    }
}
