"""
Scenario data for all 3 incident triage tasks.

Each scenario function accepts an optional `seed` parameter to produce
one of N distinct variants, preventing agents from memorising the gold path.

  create_easy_scenario(seed=0|1|2)   — Which service has OOM
  create_medium_scenario(seed=0|1|2) — Which service has bad deploy + DB leak
  create_hard_scenario(seed=0|1|2)   — Which config is misconfigured

All data is pure Python dicts — no real infrastructure.
"""

import copy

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
    "api-gateway":      {"port": "8080", "version": "3.2.1", "max_connections": "500", "timeout_ms": "30000", "rate_limit": "1000", "upstream_host": "user-service"},
    "auth-service":     {"port": "8080", "version": "2.1.0", "jwt_expiry": "3600", "ssl_cert_expiry_days": "365", "max_sessions": "10000"},
    "user-service":     {"port": "8080", "version": "2.3.1", "max_memory": "512m", "pool_size": "20", "cache_ttl": "300"},
    "payment-service":  {"port": "8080", "version": "4.0.2", "max_retries": "3", "timeout_ms": "10000", "pool_size": "15"},
    "database":         {"port": "5432", "version": "15.4", "max_connections": "100", "shared_buffers": "256MB", "wal_level": "replica"},
    "load-balancer":    {"port": "80", "version": "1.25.3", "health_check_port": "8080", "health_check_interval": "10", "backend_timeout": "30000", "algorithm": "round-robin"},
    "message-queue":    {"port": "5672", "version": "3.12.0", "max_queue_size": "100000", "prefetch_count": "10", "ack_timeout": "30000"},
    "redis-cache":      {"port": "6379", "version": "7.2.0", "max_memory": "2gb", "eviction_policy": "allkeys-lru", "max_clients": "1000"},
}


def _make_services():
    """Create a clean set of fully healthy services."""
    services = {}
    for name in SERVICE_NAMES:
        services[name] = {
            "status": "healthy",
            "metrics": dict(HEALTHY_DEFAULTS[name]),
            "config": dict(DEFAULT_CONFIGS[name]),
        }
    return services


# ─────────────────────────────────────────────────────────────────────
# TASK 1: EASY — Service Down (OOM)
# 3 seeds: which service is OOM
# ─────────────────────────────────────────────────────────────────────

# Seed configs for easy task
_EASY_SEEDS = [
    {
        "target_service": "user-service",
        "crash_time": "14:23",
        "heap_size": "512MB",
        "alert_id": "ALT-1001",
        "cascade_service": "api-gateway",
    },
    {
        "target_service": "auth-service",
        "crash_time": "09:47",
        "heap_size": "256MB",
        "alert_id": "ALT-1001",
        "cascade_service": "api-gateway",
    },
    {
        "target_service": "payment-service",
        "crash_time": "16:55",
        "heap_size": "512MB",
        "alert_id": "ALT-1001",
        "cascade_service": "database",
    },
]


def create_easy_scenario(seed: int = 0) -> dict:
    """Service crashed due to OutOfMemoryError. Seed determines which service."""
    cfg = _EASY_SEEDS[seed % len(_EASY_SEEDS)]
    target = cfg["target_service"]
    crash_time = cfg["crash_time"]
    heap = cfg["heap_size"]
    alert_id = cfg["alert_id"]

    services = _make_services()

    # Mark the target service as down with OOM
    services[target]["status"] = "down"
    services[target]["metrics"] = {
        "cpu": 0, "memory": 99, "latency_p99": 0, "error_rate": 100.0, "connections": 0,
    }

    h, m = crash_time.split(":")
    t = lambda offset_s: f"{h}:{m}:{offset_s:02d}"

    logs = {
        target: [
            f"[{crash_time}:01] INFO  | Request handled — 200 OK (23ms)",
            f"[{crash_time}:12] WARN  | Memory usage at 78% — approaching threshold",
            f"[{crash_time}:25] WARN  | GC pause detected: 320ms — heap pressure increasing",
            f"[{crash_time}:30] WARN  | Memory usage at 85% — consider increasing heap",
            f"[{crash_time}:41] ERROR | Failed to allocate 64MB for request buffer — heap nearly full",
            f"[{crash_time}:50] WARN  | Memory usage at 92% — critical threshold",
            f"[{crash_time}:58] ERROR | java.lang.OutOfMemoryError: Java heap space",
            f"[{crash_time}:58] ERROR | Thread 'http-handler-12' terminated due to OOM",
            f"[{crash_time}:59] FATAL | OutOfMemoryError — heap space exhausted ({heap} limit)",
            f"[{crash_time}:59] FATAL | Service shutting down — unrecoverable memory error",
            f"[{crash_time[:-1]}{int(crash_time[-1])+1:d}:05] ERROR | Health check failed — service unresponsive on port 8080",
        ],
        "api-gateway": [
            f"[{crash_time}:00] INFO  | Routing request to {target}",
            f"[{crash_time}:59] WARN  | Upstream {target} returned 503 — retrying (1/3)",
            f"[{crash_time[:-1]}{int(crash_time[-1])+1:d}:00] ERROR | Upstream {target} — all retries failed, returning 502",
        ],
    }
    # Add generic healthy logs for other services
    for svc in SERVICE_NAMES:
        if svc not in logs:
            logs[svc] = [f"[{crash_time}:00] INFO  | Service operating normally"]

    alerts = [
        {
            "id": alert_id,
            "severity": "CRITICAL",
            "service": target,
            "message": f"Service DOWN — health check failing since {crash_time}:59",
            "triggered_at": crash_time,
            "status": "firing",
        },
    ]

    return {
        "services": services,
        "logs": logs,
        "alerts": alerts,
        "target_service": target,
        "description": (
            f"🚨 INCIDENT ALERT\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"A critical alert has fired: {target} is DOWN.\n"
            f"Health checks began failing at {crash_time}:59.\n"
            f"The on-call engineer (you) needs to diagnose the root cause\n"
            f"and restore the service.\n\n"
            f"Available diagnostic commands:\n"
            f"  view_alerts, check_service, check_logs, check_metrics,\n"
            f"  check_config, update_config, restart_service,\n"
            f"  rollback_service, run_diagnostic, test_service\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        ),
    }


# ─────────────────────────────────────────────────────────────────────
# TASK 2: MEDIUM — Bad Deployment + DB Connection Leak
# 3 seeds: which service has the bad deploy / leaks DB connections
# ─────────────────────────────────────────────────────────────────────

_MEDIUM_SEEDS = [
    {
        "leak_service": "payment-service",
        "bad_version": "4.1.0-rc1",
        "previous_version": "4.0.2",
        "dependent_services": ["user-service", "auth-service", "api-gateway"],
        "leak_connections": 38,
        "alert_id": "ALT-2001",
    },
    {
        "leak_service": "auth-service",
        "bad_version": "2.2.0-beta",
        "previous_version": "2.1.0",
        "dependent_services": ["api-gateway", "user-service", "payment-service"],
        "leak_connections": 42,
        "alert_id": "ALT-2001",
    },
    {
        "leak_service": "user-service",
        "bad_version": "2.4.0-rc2",
        "previous_version": "2.3.1",
        "dependent_services": ["api-gateway", "payment-service", "auth-service"],
        "leak_connections": 35,
        "alert_id": "ALT-2001",
    },
]


def create_medium_scenario(seed: int = 0) -> dict:
    """Bad deploy caused a DB connection leak. Seed determines which service leaks."""
    cfg = _MEDIUM_SEEDS[seed % len(_MEDIUM_SEEDS)]
    leak = cfg["leak_service"]
    bad_ver = cfg["bad_version"]
    prev_ver = cfg["previous_version"]
    dependents = cfg["dependent_services"]
    leak_conns = cfg["leak_connections"]

    services = _make_services()

    # Apply the bad deploy and degraded state
    services[leak]["status"] = "degraded"
    services[leak]["metrics"] = {
        "cpu": 45, "memory": 72, "latency_p99": 8500, "error_rate": 34.2, "connections": 55,
    }
    services[leak]["config"]["version"] = bad_ver

    # database: connection pool exhausted
    services["database"]["status"] = "degraded"
    services["database"]["metrics"] = {
        "cpu": 78, "memory": 65, "latency_p99": 450, "error_rate": 12.5, "connections": 100,
    }

    # dependent services are degraded
    degraded_metrics = {
        "api-gateway":      {"cpu": 55, "memory": 48, "latency_p99": 12000, "error_rate": 18.7, "connections": 180},
        "auth-service":     {"cpu": 28, "memory": 42, "latency_p99": 7800,  "error_rate": 15.3, "connections": 75},
        "user-service":     {"cpu": 35, "memory": 50, "latency_p99": 9200,  "error_rate": 22.1, "connections": 90},
        "payment-service":  {"cpu": 45, "memory": 72, "latency_p99": 8500,  "error_rate": 34.2, "connections": 55},
    }
    for dep in dependents:
        if dep != leak:
            services[dep]["status"] = "degraded"
            services[dep]["metrics"] = dict(degraded_metrics.get(dep, HEALTHY_DEFAULTS[dep]))

    logs = {
        leak: [
            f"[13:45:00] INFO  | Deployment started: version {bad_ver} (previous: {prev_ver})",
            f"[13:45:30] INFO  | Deployment complete: version {bad_ver} — health checks passing",
            f"[14:00:01] WARN  | DB connection pool usage: 12/15 (80%)",
            f"[14:05:00] WARN  | DB connection pool usage: 14/15 (93%)",
            f"[14:05:15] ERROR | Connection pool exhausted — timeout after 10000ms",
            f"[14:07:00] ERROR | Connection leak detected? Active connections: 15, expected: ≤5",
            f"[14:10:00] ERROR | Connection pool exhausted — all 15 connections in use, 12 idle >60s",
        ],
        "database": [
            f"[13:45:00] INFO  | Connection pool: 45/100 active connections",
            f"[14:00:00] INFO  | Connection pool: 62/100 active connections",
            f"[14:05:00] WARN  | Connection pool: 85/100 — usage increasing rapidly",
            f"[14:08:00] WARN  | Connection pool: 100/100 — MAX CONNECTIONS REACHED",
            f"[14:08:05] ERROR | Cannot accept new connection — max_connections (100) exceeded",
            f"[14:10:00] WARN  | {leak_conns} connections from {leak} (expected ~15) — possible leak",
            f"[14:10:30] ERROR | Connection rejected: too many connections from {leak}",
        ],
        "api-gateway": [
            f"[14:05:00] INFO  | Routing request to {leak}",
            f"[14:05:16] WARN  | Upstream {leak} returned 500 — retrying (1/3)",
            f"[14:05:18] ERROR | Upstream {leak} — all retries failed, returning 502",
            f"[14:07:00] WARN  | Error rate across upstreams: 18.7% (threshold: 5%)",
            f"[14:08:00] ERROR | Multiple upstream failures — circuit breaker tripped",
        ],
    }
    for svc in SERVICE_NAMES:
        if svc not in logs:
            logs[svc] = [
                f"[14:05:00] WARN  | DB connection timeout — pool likely exhausted",
                f"[14:08:00] ERROR | Returning 503 to client — DB unavailable",
            ] if svc in dependents else [
                f"[14:00:00] INFO  | Service operating normally"
            ]

    alerts = [
        {
            "id": cfg["alert_id"],
            "severity": "CRITICAL",
            "service": leak,
            "message": f"HTTP 500 error rate > 30% — {leak} failing",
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
        "leak_service": leak,
        "previous_version": prev_ver,
        "dependent_services": dependents,
        "description": (
            f"🚨 INCIDENT — MULTIPLE ALERTS FIRING\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"3 alerts are currently active:\n"
            f"  [CRITICAL] {leak}: HTTP 500 rate > 30%\n"
            f"  [HIGH]     database: Connection pool at 100%\n"
            f"  [MEDIUM]   api-gateway: 502 error rate > 15%\n\n"
            f"Multiple services appear degraded. Users are reporting\n"
            f"failed requests and slow page loads.\n"
            f"Investigate the root cause and resolve the incident.\n\n"
            f"Available diagnostic commands:\n"
            f"  view_alerts, check_service, check_logs, check_metrics,\n"
            f"  check_config, update_config, restart_service,\n"
            f"  rollback_service, run_diagnostic, test_service\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        ),
    }


# ─────────────────────────────────────────────────────────────────────
# TASK 3: HARD — Cascading Failure with Red Herrings
# 3 seeds: which config is misconfigured
# ─────────────────────────────────────────────────────────────────────

_HARD_SEEDS = [
    {
        # LB health-check port is wrong
        "bug_service": "load-balancer",
        "bug_key": "health_check_port",
        "bug_wrong_value": "9999",
        "bug_fix_value": "8080",
        "description_hint": "All backends failing health checks on wrong port",
    },
    {
        # LB backend timeout is impossibly short (1ms)
        "bug_service": "load-balancer",
        "bug_key": "backend_timeout",
        "bug_wrong_value": "1",
        "bug_fix_value": "30000",
        "description_hint": "Backend connection timeouts — all services failing health check",
    },
    {
        # api-gateway has wrong upstream host for user requests
        "bug_service": "api-gateway",
        "bug_key": "upstream_host",
        "bug_wrong_value": "wrong-svc",
        "bug_fix_value": "user-service",
        "description_hint": "Routing misconfiguration — user requests failing at gateway",
    },
]


def create_hard_scenario(seed: int = 0) -> dict:
    """Cascading failure with red herrings. Seed determines the config bug."""
    cfg = _HARD_SEEDS[seed % len(_HARD_SEEDS)]
    bug_svc = cfg["bug_service"]
    bug_key = cfg["bug_key"]
    bug_wrong = cfg["bug_wrong_value"]
    bug_fix = cfg["bug_fix_value"]

    services = _make_services()

    # Apply the config bug
    services[bug_svc]["config"][bug_key] = bug_wrong

    # Backend services are all degraded (effect of the config bug)
    backends = ["api-gateway", "auth-service", "user-service", "payment-service"]
    for svc in backends:
        if svc != bug_svc:  # bug service itself might be healthy
            services[svc]["status"] = "degraded"
            services[svc]["metrics"] = {
                "cpu": 25 + (hash(svc) % 20),
                "memory": 38 + (hash(svc) % 10),
                "latency_p99": 2000 + (hash(svc) % 1500),
                "error_rate": 18.0 + (hash(svc) % 10),
                "connections": 30 + (hash(svc) % 20),
            }

    # RED HERRING 1: message-queue has high CPU (normal batch processing)
    services["message-queue"]["metrics"]["cpu"] = 82

    # RED HERRING 2: auth-service has SSL cert warning (upcoming expiry)
    services["auth-service"]["config"]["ssl_cert_expiry_days"] = "30"

    # Build logs showing symptoms
    logs = {}
    if seed == 0:
        logs["load-balancer"] = [
            "[13:30:00] INFO  | Config update applied: health_check_port changed from 8080 to 9999",
            "[13:30:10] WARN  | Health check to api-gateway:9999 — connection refused",
            "[13:30:10] WARN  | Health check to auth-service:9999 — connection refused",
            "[13:30:20] WARN  | Backend api-gateway marked UNHEALTHY (2 consecutive failures on port 9999)",
            "[13:30:40] INFO  | 0/4 backends currently healthy — all traffic being queued",
            "[13:35:00] INFO  | Periodic backend re-check: 0/4 healthy on port 9999",
        ]
    elif seed == 1:
        logs["load-balancer"] = [
            "[13:30:00] INFO  | Config update applied: backend_timeout changed from 30000ms to 1ms",
            "[13:30:05] WARN  | Health check to api-gateway: TIMEOUT (1ms)",
            "[13:30:05] WARN  | Health check to auth-service: TIMEOUT (1ms)",
            "[13:30:10] WARN  | Backend api-gateway marked UNHEALTHY (timeout on health check)",
            "[13:30:40] INFO  | 0/4 backends passing health check — timeout=1ms is too aggressive",
            "[13:35:00] INFO  | Periodic re-check: 0/4 healthy — all timing out",
        ]
    else:  # seed == 2
        logs["api-gateway"] = [
            "[13:30:00] INFO  | Config update applied: upstream_host changed to 'wrong-svc'",
            "[13:30:05] ERROR | DNS lookup failed for host 'wrong-svc'",
            "[13:30:10] ERROR | Upstream 'wrong-svc' not found — returning 502",
            "[13:30:20] ERROR | 100% of user-routed requests failing — upstream unreachable",
            "[13:35:00] ERROR | Circuit breaker OPEN for user-service route",
        ]

    # Add logs for other services
    for svc in SERVICE_NAMES:
        if svc not in logs:
            if svc == "auth-service" and seed != 2:
                logs[svc] = [
                    "[13:28:00] WARN  | SSL certificate expires in 30 days — consider renewal",
                    "[13:35:00] WARN  | Error rate at 18% due to intermittent availability",
                ]
            elif svc == "message-queue":
                logs[svc] = [
                    "[13:00:00] INFO  | Scheduled batch job started: daily-report-generation",
                    "[13:30:00] INFO  | Batch processing: 90,000/120,000 records — CPU at 82%",
                    "[13:35:01] INFO  | NOTE: High CPU is expected during daily batch window (13:00-14:00)",
                ]
            elif svc in backends:
                logs[svc] = [
                    "[13:30:30] WARN  | Traffic dropped suddenly — load balancer issue?",
                    "[13:35:00] ERROR | Error rate elevated — intermittent availability",
                ]
            else:
                logs[svc] = [f"[13:30:00] INFO  | Service operating normally"]

    # Alerts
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
    ]

    return {
        "services": services,
        "logs": logs,
        "alerts": alerts,
        "bug_service": bug_svc,
        "bug_key": bug_key,
        "bug_wrong_value": bug_wrong,
        "bug_fix_value": bug_fix,
        "description": (
            f"🚨 MAJOR INCIDENT — 4 ALERTS FIRING\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"4 alerts are currently active across the system:\n"
            f"  [CRITICAL] api-gateway: 502 rate > 25%\n"
            f"  [HIGH]     auth-service: SSL warning + 18% errors\n"
            f"  [HIGH]     payment-service: 22% payment failures\n"
            f"  [MEDIUM]   message-queue: CPU at 82%\n\n"
            f"The system appears to be in a cascading failure state.\n"
            f"Multiple services are degraded with intermittent errors.\n"
            f"This is a high-priority incident — find the root cause.\n\n"
            f"⚠️  Be methodical. Not all alerts indicate the root cause.\n"
            f"    Some symptoms may be secondary effects or unrelated.\n\n"
            f"Available diagnostic commands:\n"
            f"  view_alerts, check_service, check_logs, check_metrics,\n"
            f"  check_config, update_config, restart_service,\n"
            f"  rollback_service, run_diagnostic, test_service\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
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
