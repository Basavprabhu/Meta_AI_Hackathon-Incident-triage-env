"""
Scenario data for all 3 incident triage tasks.

Each scenario defines the complete world state: services, logs, metrics,
configs, and alerts. All data is pure Python dicts — no real infrastructure.
"""

# ─────────────────────────────────────────────────────────────────────
# Service Definitions (shared baseline for all tasks)
# ─────────────────────────────────────────────────────────────────────

SERVICE_NAMES = [
    "api-gateway",
    "auth-service",
    "user-service",
    "payment-service",
    "database",
    "load-balancer",
    "message-queue",
    "redis-cache",
]

HEALTHY_DEFAULTS = {
    "api-gateway":      {"cpu": 25, "memory": 40, "latency_p99": 45,  "error_rate": 0.1, "connections": 120},
    "auth-service":     {"cpu": 15, "memory": 35, "latency_p99": 20,  "error_rate": 0.0, "connections": 80},
    "user-service":     {"cpu": 20, "memory": 45, "latency_p99": 30,  "error_rate": 0.0, "connections": 95},
    "payment-service":  {"cpu": 18, "memory": 38, "latency_p99": 55,  "error_rate": 0.0, "connections": 60},
    "database":         {"cpu": 30, "memory": 50, "latency_p99": 8,   "error_rate": 0.0, "connections": 45},
    "load-balancer":    {"cpu": 10, "memory": 20, "latency_p99": 2,   "error_rate": 0.0, "connections": 200},
    "message-queue":    {"cpu": 22, "memory": 30, "latency_p99": 12,  "error_rate": 0.0, "connections": 50},
    "redis-cache":      {"cpu": 12, "memory": 60, "latency_p99": 1,   "error_rate": 0.0, "connections": 150},
}

DEFAULT_CONFIGS = {
    "api-gateway":      {"port": "8080", "version": "3.2.1", "max_connections": "500", "timeout_ms": "30000", "rate_limit": "1000"},
    "auth-service":     {"port": "8080", "version": "2.1.0", "jwt_expiry": "3600", "ssl_cert_expiry_days": "365", "max_sessions": "10000"},
    "user-service":     {"port": "8080", "version": "2.3.1", "max_memory": "512m", "pool_size": "20", "cache_ttl": "300"},
    "payment-service":  {"port": "8080", "version": "4.0.2", "max_retries": "3", "timeout_ms": "10000", "pool_size": "15"},
    "database":         {"port": "5432", "version": "15.4", "max_connections": "100", "shared_buffers": "256MB", "wal_level": "replica"},
    "load-balancer":    {"port": "80", "version": "1.25.3", "health_check_port": "8080", "health_check_interval": "10", "algorithm": "round-robin"},
    "message-queue":    {"port": "5672", "version": "3.12.0", "max_queue_size": "100000", "prefetch_count": "10", "ack_timeout": "30000"},
    "redis-cache":      {"port": "6379", "version": "7.2.0", "max_memory": "2gb", "eviction_policy": "allkeys-lru", "max_clients": "1000"},
}


# ─────────────────────────────────────────────────────────────────────
# TASK 1: EASY — Service Down (OOM)
# ─────────────────────────────────────────────────────────────────────

def create_easy_scenario():
    """User-service crashed due to OutOfMemoryError."""
    services = {}
    for name in SERVICE_NAMES:
        services[name] = {
            "status": "healthy",
            "metrics": dict(HEALTHY_DEFAULTS[name]),
            "config": dict(DEFAULT_CONFIGS[name]),
        }

    # user-service is DOWN with OOM
    services["user-service"]["status"] = "down"
    services["user-service"]["metrics"] = {
        "cpu": 0, "memory": 99, "latency_p99": 0, "error_rate": 100.0, "connections": 0,
    }

    logs = {
        "user-service": [
            "[14:20:01] INFO  | Request handled: GET /api/users/456 — 200 OK (23ms)",
            "[14:20:05] INFO  | Request handled: POST /api/users — 201 Created (45ms)",
            "[14:21:12] WARN  | Memory usage at 78% — approaching threshold",
            "[14:21:45] WARN  | GC pause detected: 320ms — heap pressure increasing",
            "[14:22:01] WARN  | Memory usage at 85% — consider increasing heap size",
            "[14:22:30] ERROR | Failed to allocate 64MB for request buffer — heap nearly full",
            "[14:22:45] WARN  | Memory usage at 92% — critical threshold reached",
            "[14:23:01] ERROR | java.lang.OutOfMemoryError: Java heap space",
            "[14:23:01] ERROR | Thread 'http-handler-12' terminated due to OOM",
            "[14:23:02] FATAL | OutOfMemoryError — heap space exhausted (512MB limit)",
            "[14:23:02] FATAL | Service shutting down — unrecoverable memory error",
            "[14:23:05] ERROR | Health check failed — service unresponsive on port 8080",
            "[14:23:15] ERROR | Health check failed — 3 consecutive failures, marking DOWN",
        ],
        "api-gateway": [
            "[14:20:00] INFO  | Routing request to user-service: GET /api/users/456",
            "[14:23:06] WARN  | Upstream user-service returned 503 — retrying (1/3)",
            "[14:23:07] WARN  | Upstream user-service returned 503 — retrying (2/3)",
            "[14:23:08] ERROR | Upstream user-service — all retries failed, returning 502",
            "[14:23:20] WARN  | Upstream user-service health check failing",
        ],
        "auth-service": [
            "[14:20:00] INFO  | Token validated for user_id=456",
            "[14:22:00] INFO  | Token validated for user_id=789",
            "[14:23:10] INFO  | Token validated for user_id=123",
        ],
        "payment-service": [
            "[14:20:00] INFO  | Payment processed: order_id=ORD-9912 amount=$49.99",
            "[14:22:00] INFO  | Payment processed: order_id=ORD-9913 amount=$129.00",
        ],
        "database": [
            "[14:20:00] INFO  | Connection pool: 45/100 active connections",
            "[14:22:00] INFO  | Query executed: SELECT * FROM users WHERE id=456 (2ms)",
            "[14:23:00] INFO  | Connection pool: 44/100 active connections",
        ],
        "load-balancer": [
            "[14:20:00] INFO  | Health check passed: all 5 backends healthy",
            "[14:23:06] WARN  | Backend user-service:8080 failed health check",
            "[14:23:16] WARN  | Backend user-service:8080 marked DOWN (3 failures)",
        ],
        "message-queue": [
            "[14:20:00] INFO  | Queue depth: 120 messages, consumer lag: 5",
            "[14:22:00] INFO  | Queue depth: 85 messages, consumer lag: 2",
        ],
        "redis-cache": [
            "[14:20:00] INFO  | Cache hit ratio: 94.2%, memory usage: 58%",
            "[14:22:00] INFO  | Cache hit ratio: 93.8%, memory usage: 59%",
        ],
    }

    alerts = [
        {
            "id": "ALT-1001",
            "severity": "CRITICAL",
            "service": "user-service",
            "message": "Service DOWN — health check failing since 14:23:05",
            "triggered_at": "14:23:15",
            "status": "firing",
        },
    ]

    return {
        "services": services,
        "logs": logs,
        "alerts": alerts,
        "description": (
            "🚨 INCIDENT ALERT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "A critical alert has fired: user-service is DOWN.\n"
            "Health checks began failing at 14:23:05.\n"
            "The on-call engineer (you) needs to diagnose the root cause\n"
            "and restore the service.\n\n"
            "Available diagnostic commands:\n"
            "  view_alerts, check_service, check_logs, check_metrics,\n"
            "  check_config, update_config, restart_service,\n"
            "  rollback_service, run_diagnostic, test_service\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        ),
    }


# ─────────────────────────────────────────────────────────────────────
# TASK 2: MEDIUM — Bad Deployment + DB Connection Leak
# ─────────────────────────────────────────────────────────────────────

def create_medium_scenario():
    """Payment-service bad deploy caused a DB connection leak → cascading failures."""
    services = {}
    for name in SERVICE_NAMES:
        services[name] = {
            "status": "healthy",
            "metrics": dict(HEALTHY_DEFAULTS[name]),
            "config": dict(DEFAULT_CONFIGS[name]),
        }

    # payment-service: bad deploy, leaking DB connections
    services["payment-service"]["status"] = "degraded"
    services["payment-service"]["metrics"] = {
        "cpu": 45, "memory": 72, "latency_p99": 8500, "error_rate": 34.2, "connections": 55,
    }
    services["payment-service"]["config"]["version"] = "4.1.0-rc1"  # The bad deploy

    # database: connection pool exhausted
    services["database"]["status"] = "degraded"
    services["database"]["metrics"] = {
        "cpu": 78, "memory": 65, "latency_p99": 450, "error_rate": 12.5, "connections": 100,
    }

    # api-gateway: returning 502s due to failing upstreams
    services["api-gateway"]["status"] = "degraded"
    services["api-gateway"]["metrics"] = {
        "cpu": 55, "memory": 48, "latency_p99": 12000, "error_rate": 18.7, "connections": 180,
    }

    # user-service: can't get DB connections
    services["user-service"]["status"] = "degraded"
    services["user-service"]["metrics"] = {
        "cpu": 35, "memory": 50, "latency_p99": 9200, "error_rate": 22.1, "connections": 90,
    }

    # auth-service: also struggling with DB
    services["auth-service"]["status"] = "degraded"
    services["auth-service"]["metrics"] = {
        "cpu": 28, "memory": 42, "latency_p99": 7800, "error_rate": 15.3, "connections": 75,
    }

    logs = {
        "payment-service": [
            "[13:45:00] INFO  | Deployment started: version 4.1.0-rc1 (previous: 4.0.2)",
            "[13:45:30] INFO  | Deployment complete: version 4.1.0-rc1 — all health checks passing",
            "[13:50:00] INFO  | Payment processed: order_id=ORD-10201 amount=$89.99",
            "[14:00:01] WARN  | DB connection pool usage: 12/15 (80%)",
            "[14:05:00] WARN  | DB connection pool usage: 14/15 (93%)",
            "[14:05:15] ERROR | Connection pool exhausted — timeout after 10000ms waiting for connection",
            "[14:05:20] ERROR | Failed to process payment order_id=ORD-10215: connection timeout",
            "[14:06:00] ERROR | Connection pool exhausted — timeout after 10000ms waiting for connection",
            "[14:06:05] ERROR | 5 requests queued waiting for DB connection",
            "[14:07:00] ERROR | Connection leak detected? Active connections: 15, expected max: 15",
            "[14:08:00] ERROR | HTTP 500 returned for POST /api/payments — database unavailable",
            "[14:10:00] ERROR | Connection pool exhausted — all 15 connections in use, 12 idle > 60s",
        ],
        "database": [
            "[13:45:00] INFO  | Connection pool: 45/100 active connections",
            "[14:00:00] INFO  | Connection pool: 62/100 active connections",
            "[14:05:00] WARN  | Connection pool: 85/100 — usage increasing rapidly",
            "[14:07:00] WARN  | Connection pool: 95/100 — approaching limit",
            "[14:08:00] WARN  | Connection pool: 100/100 — MAX CONNECTIONS REACHED",
            "[14:08:05] ERROR | Cannot accept new connection — max_connections (100) exceeded",
            "[14:08:10] ERROR | Connection rejected from user-service: pool full",
            "[14:09:00] ERROR | Connection rejected from auth-service: pool full",
            "[14:10:00] WARN  | 38 connections from payment-service (expected ~15) — possible leak",
            "[14:10:30] ERROR | Connection rejected: too many connections from 10.0.1.5 (payment-service)",
        ],
        "api-gateway": [
            "[14:05:00] INFO  | Routing request to payment-service: POST /api/payments",
            "[14:05:16] WARN  | Upstream payment-service returned 500 — retrying (1/3)",
            "[14:05:17] WARN  | Upstream payment-service returned 500 — retrying (2/3)",
            "[14:05:18] ERROR | Upstream payment-service — all retries failed, returning 502",
            "[14:06:00] ERROR | Upstream user-service returned 504 Gateway Timeout",
            "[14:07:00] WARN  | Error rate across upstreams: 18.7% (threshold: 5%)",
            "[14:08:00] ERROR | Multiple upstream failures — circuit breaker tripped for payment-service",
        ],
        "user-service": [
            "[14:05:00] INFO  | Request: GET /api/users/789 — processing",
            "[14:05:12] ERROR | DB connection timeout after 10000ms — pool likely exhausted",
            "[14:06:00] ERROR | Failed to query users table: connection timeout",
            "[14:07:00] WARN  | 22% of requests failing due to DB connection issues",
            "[14:08:00] ERROR | DB connection timeout — returning 503 to client",
        ],
        "auth-service": [
            "[14:06:00] INFO  | Token validation request for user_id=123",
            "[14:06:08] ERROR | DB connection timeout — cannot validate token against DB",
            "[14:07:00] WARN  | Falling back to cached tokens — DB unavailable",
            "[14:08:00] ERROR | Cache miss for user_id=456 — cannot authenticate without DB",
        ],
        "load-balancer": [
            "[14:00:00] INFO  | Health check passed: all backends healthy",
            "[14:06:00] WARN  | Backend payment-service:8080 — response time > 5000ms",
            "[14:08:00] WARN  | Degraded backends: payment-service, user-service",
        ],
        "message-queue": [
            "[14:00:00] INFO  | Queue depth: 150 messages, consumer lag: 3",
            "[14:05:00] INFO  | Queue depth: 420 messages — consumer lag increasing",
            "[14:08:00] WARN  | Queue depth: 980 messages — payment processing backed up",
        ],
        "redis-cache": [
            "[14:00:00] INFO  | Cache hit ratio: 94.5%, memory usage: 55%",
            "[14:06:00] INFO  | Cache hit ratio: 91.2%, memory usage: 58%",
            "[14:08:00] INFO  | Auth token cache serving 40% of auth requests (DB fallback)",
        ],
    }

    alerts = [
        {
            "id": "ALT-2001",
            "severity": "CRITICAL",
            "service": "payment-service",
            "message": "HTTP 500 error rate > 30% — payment processing failing",
            "triggered_at": "14:08:00",
            "status": "firing",
        },
        {
            "id": "ALT-2002",
            "severity": "HIGH",
            "service": "database",
            "message": "Connection pool at 100% — new connections being rejected",
            "triggered_at": "14:08:05",
            "status": "firing",
        },
        {
            "id": "ALT-2003",
            "severity": "MEDIUM",
            "service": "api-gateway",
            "message": "502 error rate > 15% — upstream failures detected",
            "triggered_at": "14:07:00",
            "status": "firing",
        },
    ]

    return {
        "services": services,
        "logs": logs,
        "alerts": alerts,
        "description": (
            "🚨 INCIDENT — MULTIPLE ALERTS FIRING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "3 alerts are currently active:\n"
            "  [CRITICAL] payment-service: HTTP 500 rate > 30%\n"
            "  [HIGH]     database: Connection pool at 100%\n"
            "  [MEDIUM]   api-gateway: 502 error rate > 15%\n\n"
            "Multiple services appear degraded. Users are reporting\n"
            "failed payments and slow page loads.\n"
            "Investigate the root cause and resolve the incident.\n\n"
            "Available diagnostic commands:\n"
            "  view_alerts, check_service, check_logs, check_metrics,\n"
            "  check_config, update_config, restart_service,\n"
            "  rollback_service, run_diagnostic, test_service\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        ),
    }


# ─────────────────────────────────────────────────────────────────────
# TASK 3: HARD — Cascading Failure with Red Herrings
# ─────────────────────────────────────────────────────────────────────

def create_hard_scenario():
    """Load-balancer misconfigured health check port. SSL cert + MQ CPU are red herrings."""
    services = {}
    for name in SERVICE_NAMES:
        services[name] = {
            "status": "healthy",
            "metrics": dict(HEALTHY_DEFAULTS[name]),
            "config": dict(DEFAULT_CONFIGS[name]),
        }

    # load-balancer: wrong health check port (9999 instead of 8080)!
    services["load-balancer"]["config"]["health_check_port"] = "9999"
    # LB itself is healthy — it's just misconfigured
    services["load-balancer"]["metrics"] = {
        "cpu": 15, "memory": 22, "latency_p99": 3, "error_rate": 0.0, "connections": 210,
    }

    # Services are flapping because LB keeps marking them unhealthy
    services["api-gateway"]["status"] = "degraded"
    services["api-gateway"]["metrics"] = {
        "cpu": 40, "memory": 45, "latency_p99": 2500, "error_rate": 25.3, "connections": 95,
    }

    services["auth-service"]["status"] = "degraded"
    services["auth-service"]["metrics"] = {
        "cpu": 20, "memory": 38, "latency_p99": 1800, "error_rate": 18.0, "connections": 40,
    }

    services["payment-service"]["status"] = "degraded"
    services["payment-service"]["metrics"] = {
        "cpu": 22, "memory": 40, "latency_p99": 3200, "error_rate": 22.5, "connections": 30,
    }

    services["user-service"]["status"] = "degraded"
    services["user-service"]["metrics"] = {
        "cpu": 18, "memory": 42, "latency_p99": 2800, "error_rate": 20.1, "connections": 45,
    }

    # RED HERRING 1: message-queue has high CPU (normal batch processing)
    services["message-queue"]["metrics"] = {
        "cpu": 82, "memory": 45, "latency_p99": 15, "error_rate": 0.0, "connections": 55,
    }

    # RED HERRING 2: redis-cache has elevated evictions (symptom, not cause)
    services["redis-cache"]["metrics"] = {
        "cpu": 18, "memory": 78, "latency_p99": 3, "error_rate": 0.0, "connections": 180,
    }

    logs = {
        "load-balancer": [
            "[13:30:00] INFO  | Config update applied: health_check_port changed from 8080 to 9999",
            "[13:30:00] INFO  | Reloading health check configuration...",
            "[13:30:10] WARN  | Health check to api-gateway:9999 — connection refused",
            "[13:30:10] WARN  | Health check to auth-service:9999 — connection refused",
            "[13:30:10] WARN  | Health check to user-service:9999 — connection refused",
            "[13:30:10] WARN  | Health check to payment-service:9999 — connection refused",
            "[13:30:20] WARN  | Backend api-gateway marked UNHEALTHY (2 consecutive failures on port 9999)",
            "[13:30:20] WARN  | Backend auth-service marked UNHEALTHY (2 consecutive failures on port 9999)",
            "[13:30:30] INFO  | Removing unhealthy backends from rotation",
            "[13:30:40] INFO  | 0/4 backends currently healthy — all traffic being queued",
            "[13:31:00] WARN  | Re-checking backends... api-gateway:9999 — connection refused",
            "[13:32:00] WARN  | Backends still failing health check on port 9999",
            "[13:35:00] INFO  | Periodic backend re-check: 0/4 healthy on port 9999",
        ],
        "api-gateway": [
            "[13:30:00] INFO  | Request handling normal — 120 active connections",
            "[13:30:25] WARN  | Load balancer stopped sending traffic — removed from rotation?",
            "[13:30:30] INFO  | Traffic resumed briefly — load balancer retry",
            "[13:31:00] WARN  | Intermittent traffic — getting removed/re-added to LB pool",
            "[13:32:00] ERROR | Connection spike after LB re-added backend — 502 errors",
            "[13:33:00] WARN  | Traffic pattern unstable — requests arriving in bursts",
            "[13:35:00] ERROR | 25% error rate — upstream backends intermittently unavailable",
        ],
        "auth-service": [
            "[13:25:00] INFO  | Token validated for user_id=100",
            "[13:28:00] WARN  | SSL certificate expires in 30 days — consider renewal",
            "[13:28:01] WARN  | Certificate CN=auth.internal.svc — expiry: 2024-02-15",
            "[13:30:30] WARN  | Traffic dropped suddenly — load balancer issue?",
            "[13:31:00] INFO  | Traffic resumed — intermittent pattern",
            "[13:33:00] ERROR | Request timeouts increasing — clients retrying",
            "[13:35:00] WARN  | Error rate at 18% due to intermittent availability",
        ],
        "payment-service": [
            "[13:30:00] INFO  | Payment processed: order_id=ORD-11001 ($34.99)",
            "[13:30:30] WARN  | Load balancer health check missed — not receiving traffic",
            "[13:31:00] WARN  | Traffic intermittent — being rotated in/out of LB pool",
            "[13:33:00] ERROR | Client timeouts — requests taking > 3000ms",
            "[13:35:00] ERROR | 22% of payment requests failing — intermittent upstream",
        ],
        "user-service": [
            "[13:30:00] INFO  | Request: GET /api/users/123 — 200 OK",
            "[13:30:25] WARN  | Traffic dropped — removed from LB rotation",
            "[13:31:00] WARN  | Sporadic traffic — load balancer flapping",
            "[13:33:00] ERROR | Connection errors when LB re-routes traffic suddenly",
            "[13:35:00] WARN  | Error rate at 20% — intermittent availability",
        ],
        "database": [
            "[13:30:00] INFO  | Connection pool: 42/100 active",
            "[13:33:00] INFO  | Query latency normal: avg 5ms, p99 8ms",
            "[13:35:00] INFO  | Connection pool: 48/100 — slight increase from retries",
        ],
        "message-queue": [
            "[13:00:00] INFO  | Scheduled batch job started: daily-report-generation",
            "[13:15:00] INFO  | Batch processing: 45,000/120,000 records processed",
            "[13:30:00] INFO  | Batch processing: 90,000/120,000 records processed — CPU at 82%",
            "[13:35:00] INFO  | Batch processing: 108,000/120,000 records — ETA 5 minutes",
            "[13:35:01] INFO  | NOTE: High CPU is expected during daily batch window (13:00-14:00)",
        ],
        "redis-cache": [
            "[13:30:00] INFO  | Cache hit ratio: 93.5%, memory usage: 72%",
            "[13:31:00] WARN  | Eviction rate increased — 450 keys/sec (normal: 50/sec)",
            "[13:32:00] WARN  | Cache thrashing detected — clients retrying failed requests",
            "[13:33:00] INFO  | Eviction spike is from retry storms, not memory pressure",
            "[13:35:00] WARN  | Cache hit ratio dropped to 78% — client retry pattern",
        ],
    }

    alerts = [
        {
            "id": "ALT-3001",
            "severity": "CRITICAL",
            "service": "api-gateway",
            "message": "502 error rate > 25% — multiple upstreams returning errors",
            "triggered_at": "13:35:00",
            "status": "firing",
        },
        {
            "id": "ALT-3002",
            "severity": "HIGH",
            "service": "auth-service",
            "message": "SSL certificate warning + elevated error rate (18%)",
            "triggered_at": "13:33:00",
            "status": "firing",
        },
        {
            "id": "ALT-3003",
            "severity": "HIGH",
            "service": "payment-service",
            "message": "Payment timeouts — 22% failure rate",
            "triggered_at": "13:33:00",
            "status": "firing",
        },
        {
            "id": "ALT-3004",
            "severity": "MEDIUM",
            "service": "message-queue",
            "message": "CPU usage at 82% — exceeds warning threshold",
            "triggered_at": "13:30:00",
            "status": "firing",
        },
        {
            "id": "ALT-3005",
            "severity": "MEDIUM",
            "service": "redis-cache",
            "message": "Cache eviction rate 9x normal — possible memory pressure",
            "triggered_at": "13:31:00",
            "status": "firing",
        },
    ]

    return {
        "services": services,
        "logs": logs,
        "alerts": alerts,
        "description": (
            "🚨 MAJOR INCIDENT — 5 ALERTS FIRING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "5 alerts are currently active across the system:\n"
            "  [CRITICAL] api-gateway: 502 rate > 25%\n"
            "  [HIGH]     auth-service: SSL warning + 18% errors\n"
            "  [HIGH]     payment-service: 22% payment failures\n"
            "  [MEDIUM]   message-queue: CPU at 82%\n"
            "  [MEDIUM]   redis-cache: Evictions 9x normal\n\n"
            "The system appears to be in a cascading failure state.\n"
            "Multiple services are degraded with intermittent errors.\n"
            "This is a high-priority incident — find the root cause.\n\n"
            "⚠️  Be methodical. Not all alerts may indicate the root cause.\n"
            "    Some symptoms may be secondary effects or unrelated.\n\n"
            "Available diagnostic commands:\n"
            "  view_alerts, check_service, check_logs, check_metrics,\n"
            "  check_config, update_config, restart_service,\n"
            "  rollback_service, run_diagnostic, test_service\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        ),
    }


# ─────────────────────────────────────────────────────────────────────
# Diagnostic checks (used by run_diagnostic tool)
# ─────────────────────────────────────────────────────────────────────

DIAGNOSTIC_CHECKS = {
    "connectivity": "Tests network connectivity and port availability",
    "disk": "Checks disk usage and I/O performance",
    "memory": "Deep memory analysis including heap dumps",
    "cpu": "CPU profiling and thread analysis",
    "dns": "DNS resolution tests",
    "ssl": "SSL certificate validation and chain verification",
}
