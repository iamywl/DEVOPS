rootProject.name = "ticketing-services"

include(
    "common",
    "edge-gateway",
    "queue-service",
    "catalog-search-service",
    "inventory-lock-service",
    "order-payment-service",
    "settlement-ledger-service",
    "notification-audit-worker",
)
