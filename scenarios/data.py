"""Scenario data for all incident triage tasks."""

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
    "api-gateway": {"cpu": 25, "memory": 40, "latency_p99": 45, "error_rate": 0.1, "connections": 120},
    "auth-service": {"cpu": 15, "memory": 35, "latency_p99": 20, "error_rate": 0.0, "connections": 80},
    "user-service": {"cpu": 20, "memory": 45, "latency_p99": 30, "error_rate": 0.0, "connections": 95},
    "payment-service": {"cpu": 18, "memory": 38, "latency_p99": 55, "error_rate": 0.0, "connections": 60},
    "database": {"cpu": 30, "memory": 50, "latency_p99": 8, "error_rate": 0.0, "connections": 45},
    "load-balancer": {"cpu": 10, "memory": 20, "latency_p99": 2, "error_rate": 0.0, "connections": 200},
    "message-queue": {"cpu": 22, "memory": 30, "latency_p99": 12, "error_rate": 0.0, "connections": 50},
    "redis-cache": {"cpu": 12, "memory": 60, "latency_p99": 1, "error_rate": 0.0, "connections": 150},
}

DEFAULT_CONFIGS = {
    "api-gateway": {
        "port": "8080",
        "version": "3.2.1",
        "max_connections": "500",
        "timeout_ms": "30000",
        "rate_limit": "1000",
        "upstream_host": "user-service",
    },
    "auth-service": {
        "port": "8080",
        "version": "2.1.0",
        "jwt_expiry": "3600",
        "ssl_cert_expiry_days": "365",
        "max_sessions": "10000",
    },
    "user-service": {
        "port": "8080",
        "version": "2.3.1",
        "max_memory": "512m",
        "pool_size": "20",
        "cache_ttl": "300",
    },
    "payment-service": {
        "port": "8080",
        "version": "4.0.2",
        "max_retries": "3",
        "timeout_ms": "10000",
        "pool_size": "15",
    },
    "database": {
        "port": "5432",
        "version": "15.4",
        "max_connections": "100",
        "shared_buffers": "256MB",
        "wal_level": "replica",
    },
    "load-balancer": {
        "port": "80",
        "version": "1.25.3",
        "health_check_port": "8080",
        "health_check_interval": "10",
        "backend_timeout": "30000",
        "algorithm": "round-robin",
    },
    "message-queue": {
        "port": "5672",
        "version": "3.12.0",
        "max_queue_size": "100000",
        "prefetch_count": "10",
        "ack_timeout": "30000",
    },
    "redis-cache": {
        "port": "6379",
        "version": "7.2.0",
        "max_memory": "2gb",
        "eviction_policy": "allkeys-lru",
        "max_clients": "1000",
    },
}

COMMON_TOOL_LIST = (
    "Available tools:\n"
    "  view_alerts, check_service, check_logs, check_metrics,\n"
    "  check_config, update_config, restart_service, rollback_service,\n"
    "  run_diagnostic, test_service, view_dashboard, view_deploy_history,\n"
    "  lookup_runbook, view_recent_incidents, check_ownership, update_ticket"
)


def _make_services():
    services = {}
    for name in SERVICE_NAMES:
        services[name] = {
            "status": "healthy",
            "metrics": dict(HEALTHY_DEFAULTS[name]),
            "config": dict(DEFAULT_CONFIGS[name]),
        }
    return services


def _make_service_owners():
    return {
        "api-gateway": {
            "team": "traffic-platform",
            "primary": "Aarav K.",
            "secondary": "Mina R.",
            "escalation": "#traffic-oncall / pager TRAFFIC-P1",
        },
        "auth-service": {
            "team": "identity-platform",
            "primary": "Lena C.",
            "secondary": "Omar P.",
            "escalation": "#identity-oncall / pager ID-P1",
        },
        "user-service": {
            "team": "profile-experience",
            "primary": "Riya N.",
            "secondary": "Jon E.",
            "escalation": "#profile-oncall / pager PROFILE-P1",
        },
        "payment-service": {
            "team": "payments-core",
            "primary": "Mateo S.",
            "secondary": "Ishita V.",
            "escalation": "#payments-oncall / pager PAY-P1",
        },
        "database": {
            "team": "data-platform",
            "primary": "Grace W.",
            "secondary": "Nikhil T.",
            "escalation": "#db-oncall / pager DB-P1",
        },
        "load-balancer": {
            "team": "edge-platform",
            "primary": "Priya S.",
            "secondary": "Caleb D.",
            "escalation": "#edge-oncall / pager EDGE-P1",
        },
        "message-queue": {
            "team": "async-systems",
            "primary": "Harper Y.",
            "secondary": "Noah F.",
            "escalation": "#async-oncall / pager ASYNC-P1",
        },
        "redis-cache": {
            "team": "cache-platform",
            "primary": "Ethan B.",
            "secondary": "Sara M.",
            "escalation": "#cache-oncall / pager CACHE-P1",
        },
    }


def _make_ticket(ticket_id: str, severity: str, summary: str, owner: str):
    return {
        "id": ticket_id,
        "severity": severity,
        "status": "investigating",
        "summary": summary,
        "owner": owner,
        "updates": [
            {
                "at": "incident-open",
                "author": "pagerduty-bot",
                "status": "investigating",
                "note": summary,
            }
        ],
    }


def _attach_context(
    payload: dict,
    *,
    dashboard_summary: list[str],
    dashboard_services: dict,
    deploy_history: dict,
    runbooks: dict,
    recent_incidents: dict,
    service_owners: dict,
    ticket: dict,
):
    payload.update(
        {
            "dashboard": {"summary": dashboard_summary, "services": dashboard_services},
            "deploy_history": deploy_history,
            "runbooks": runbooks,
            "recent_incidents": recent_incidents,
            "service_owners": service_owners,
            "ticket": ticket,
        }
    )
    return payload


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
    cfg = _EASY_SEEDS[seed % len(_EASY_SEEDS)]
    target = cfg["target_service"]
    crash_time = cfg["crash_time"]
    heap = cfg["heap_size"]

    services = _make_services()
    services[target]["status"] = "down"
    services[target]["metrics"] = {
        "cpu": 0,
        "memory": 99,
        "latency_p99": 0,
        "error_rate": 100.0,
        "connections": 0,
    }

    logs = {
        target: [
            f"[{crash_time}:01] INFO  | Request handled - 200 OK (23ms)",
            f"[{crash_time}:12] WARN  | Memory usage at 78% - approaching threshold",
            f"[{crash_time}:25] WARN  | GC pause detected: 320ms - heap pressure increasing",
            f"[{crash_time}:41] ERROR | Failed to allocate 64MB for request buffer - heap nearly full",
            f"[{crash_time}:58] ERROR | java.lang.OutOfMemoryError: Java heap space",
            f"[{crash_time}:59] FATAL | Service shutting down - unrecoverable memory error ({heap} limit)",
        ],
        "api-gateway": [
            f"[{crash_time}:00] INFO  | Routing request to {target}",
            f"[{crash_time}:59] WARN  | Upstream {target} returned 503 - retrying (1/3)",
            f"[{crash_time}:60] ERROR | Upstream {target} - all retries failed, returning 502",
        ],
    }
    for svc in SERVICE_NAMES:
        logs.setdefault(svc, [f"[{crash_time}:00] INFO  | Service operating normally"])

    alerts = [
        {
            "id": cfg["alert_id"],
            "severity": "CRITICAL",
            "service": target,
            "message": f"Service down - health check failing since {crash_time}:59",
            "triggered_at": crash_time,
            "status": "firing",
        }
    ]

    owners = _make_service_owners()
    owners[target]["hint"] = "No deploy landed in the incident window; investigate runtime failure first."
    payload = {
        "services": services,
        "logs": logs,
        "alerts": alerts,
        "target_service": target,
        "description": (
            f"INCIDENT ALERT\n"
            f"A critical alert has fired: {target} is down.\n"
            f"Health checks began failing at {crash_time}:59.\n"
            f"The on-call engineer needs to diagnose the root cause and restore the service.\n\n"
            f"{COMMON_TOOL_LIST}"
        ),
    }
    return _attach_context(
        payload,
        dashboard_summary=[
            f"{target} availability dropped to 0% in the last 2 minutes.",
            f"{target} memory climbed from 78% to 99% before the crash.",
            "No correlated deploys landed in the last 60 minutes.",
            f"{cfg['cascade_service']} is beginning to show dependency pressure.",
        ],
        dashboard_services={
            target: ["availability: 0%", "memory: 99%", "p99 latency: no successful requests"],
            cfg["cascade_service"]: ["dependency errors are secondary", f"upstream dependency: {target}"],
        },
        deploy_history={
            target: [
                {
                    "timestamp": "12:05",
                    "change_id": "CHG-1102",
                    "actor": "platform-release",
                    "version": services[target]["config"]["version"],
                    "status": "completed",
                    "summary": "Routine deployment completed well before the crash; no obvious rollback candidate in the incident window.",
                }
            ]
        },
        runbooks={
            target: {
                "title": "Recover a service after an out-of-memory crash",
                "use_when": "A single service is down with heap pressure or OOM log lines.",
                "steps": [
                    "Inspect logs for crash signatures and memory growth.",
                    "Confirm memory saturation via metrics or diagnostics.",
                    "Restart only the affected service once the cause is understood.",
                    "Verify the service health endpoint after restart.",
                ],
                "escalation": f"Escalate to {owners[target]['team']} only if the service crashes again after restart.",
            }
        },
        recent_incidents={
            target: [
                {
                    "id": "INC-1048",
                    "started_at": "2026-03-17 09:12",
                    "severity": "SEV3",
                    "summary": "Short-lived heap spike during traffic replay",
                    "resolution": "Restarted the affected service after confirming no bad deploys or config drift.",
                }
            ]
        },
        service_owners=owners,
        ticket=_make_ticket(
            "INC-1001",
            "SEV2",
            f"{target} is down after an apparent out-of-memory crash.",
            owners[target]["team"],
        ),
    )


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
    cfg = _MEDIUM_SEEDS[seed % len(_MEDIUM_SEEDS)]
    leak = cfg["leak_service"]
    bad_ver = cfg["bad_version"]
    prev_ver = cfg["previous_version"]
    dependents = cfg["dependent_services"]
    leak_conns = cfg["leak_connections"]

    services = _make_services()
    services[leak]["status"] = "degraded"
    services[leak]["metrics"] = {"cpu": 45, "memory": 72, "latency_p99": 8500, "error_rate": 34.2, "connections": 55}
    services[leak]["config"]["version"] = bad_ver
    services["database"]["status"] = "degraded"
    services["database"]["metrics"] = {"cpu": 78, "memory": 65, "latency_p99": 450, "error_rate": 12.5, "connections": 100}

    degraded_metrics = {
        "api-gateway": {"cpu": 55, "memory": 48, "latency_p99": 12000, "error_rate": 18.7, "connections": 180},
        "auth-service": {"cpu": 28, "memory": 42, "latency_p99": 7800, "error_rate": 15.3, "connections": 75},
        "user-service": {"cpu": 35, "memory": 50, "latency_p99": 9200, "error_rate": 22.1, "connections": 90},
        "payment-service": {"cpu": 45, "memory": 72, "latency_p99": 8500, "error_rate": 34.2, "connections": 55},
    }
    for dep in dependents:
        if dep != leak:
            services[dep]["status"] = "degraded"
            services[dep]["metrics"] = dict(degraded_metrics[dep])

    logs = {
        leak: [
            f"[13:45:00] INFO  | Deployment started: version {bad_ver} (previous: {prev_ver})",
            f"[13:45:30] INFO  | Deployment complete: version {bad_ver} - health checks passing",
            "[14:05:15] ERROR | Connection pool exhausted - timeout after 10000ms",
            "[14:07:00] ERROR | Connection leak detected? Active connections far above steady-state baseline",
            "[14:10:00] ERROR | Connection pool exhausted - leaked idle connections never returned",
        ],
        "database": [
            "[14:05:00] WARN  | Connection pool: 85/100 - usage increasing rapidly",
            "[14:08:00] WARN  | Connection pool: 100/100 - max connections reached",
            "[14:08:05] ERROR | Cannot accept new connection - max_connections (100) exceeded",
            f"[14:10:00] WARN  | {leak_conns} connections from {leak} (expected ~15) - possible leak",
        ],
        "api-gateway": [
            f"[14:05:00] INFO  | Routing request to {leak}",
            f"[14:05:18] ERROR | Upstream {leak} - all retries failed, returning 502",
            "[14:08:00] ERROR | Multiple upstream failures - circuit breaker tripped",
        ],
    }
    for svc in SERVICE_NAMES:
        if svc not in logs:
            if svc in dependents:
                logs[svc] = [
                    "[14:05:00] WARN  | DB connection timeout - pool likely exhausted",
                    "[14:08:00] ERROR | Returning 503 to client - DB unavailable",
                ]
            else:
                logs[svc] = ["[14:00:00] INFO  | Service operating normally"]

    alerts = [
        {
            "id": cfg["alert_id"],
            "severity": "CRITICAL",
            "service": leak,
            "message": f"HTTP 500 error rate > 30% - {leak} failing",
            "triggered_at": "14:08:00",
            "status": "firing",
        },
        {
            "id": "ALT-2002",
            "severity": "HIGH",
            "service": "database",
            "message": "Connection pool at 100% - new connections are being rejected",
            "triggered_at": "14:08:05",
            "status": "firing",
        },
        {
            "id": "ALT-2003",
            "severity": "MEDIUM",
            "service": "api-gateway",
            "message": "502 error rate > 15% - upstream failures detected",
            "triggered_at": "14:07:00",
            "status": "firing",
        },
    ]

    owners = _make_service_owners()
    owners[leak]["hint"] = "This team owns the only recent deploy that aligns with the outage start."
    owners["database"]["hint"] = "Database pain is secondary until the leaking caller is contained."
    payload = {
        "services": services,
        "logs": logs,
        "alerts": alerts,
        "leak_service": leak,
        "previous_version": prev_ver,
        "dependent_services": dependents,
        "description": (
            "INCIDENT - MULTIPLE ALERTS FIRING\n"
            f"3 alerts are active across the stack and {leak} is the first degraded service.\n"
            "Users are reporting failed requests and slow page loads.\n"
            "Investigate the root cause and resolve the incident.\n\n"
            f"{COMMON_TOOL_LIST}"
        ),
    }
    return _attach_context(
        payload,
        dashboard_summary=[
            f"{leak} error rate is above 30% after a recent deploy.",
            "Database connections are pinned at 100/100 and still rising.",
            "API gateway 502s are downstream symptoms, not the first failing component.",
            "User-facing latency doubled over the last 10 minutes.",
        ],
        dashboard_services={
            leak: [
                "deployment marker at 13:45 aligns with the first regression",
                "connection usage keeps climbing instead of returning to baseline",
            ],
            "database": ["pool saturation: 100/100", f"top connection source: {leak}"],
        },
        deploy_history={
            leak: [
                {
                    "timestamp": "13:45",
                    "change_id": "CHG-2201",
                    "actor": "release-bot",
                    "version": bad_ver,
                    "status": "completed",
                    "summary": f"Promoted {leak} to {bad_ver}; regression window starts immediately afterward.",
                },
                {
                    "timestamp": "09:20",
                    "change_id": "CHG-2192",
                    "actor": "release-bot",
                    "version": prev_ver,
                    "status": "completed",
                    "summary": f"Last known good release for {leak}.",
                },
            ],
            "database": [
                {
                    "timestamp": "08:10",
                    "change_id": "CHG-2180",
                    "actor": "db-automation",
                    "version": services["database"]["config"]["version"],
                    "status": "completed",
                    "summary": "Routine backup tuning; unrelated to the current connection leak.",
                }
            ],
        },
        runbooks={
            "database": {
                "title": "Database pool exhaustion caused by an upstream leak",
                "use_when": "Database is rejecting new connections and one service is over-consuming the pool.",
                "steps": [
                    "Identify the leaking caller from logs or diagnostics.",
                    "Rollback or disable the leaking deployment.",
                    "Restart the database only after the leak source is contained.",
                    "Verify one affected downstream service after the restart.",
                ],
                "escalation": "Escalate to data-platform only if the pool stays saturated after the leak source is rolled back.",
            },
            leak: {
                "title": "Rollback a bad deployment that leaks database connections",
                "use_when": "A newly deployed backend starts timing out and database usage climbs without recovery.",
                "steps": [
                    "Confirm the regression window using deploy history.",
                    "Inspect service logs for leaked or idle connections.",
                    "Rollback to the previous healthy version.",
                    "Coordinate a DB restart to clear stale connections.",
                ],
                "escalation": f"Escalate to {owners[leak]['team']} if rollback fails or the issue reproduces.",
            },
        },
        recent_incidents={
            leak: [
                {
                    "id": "INC-2077",
                    "started_at": "2026-02-28 11:06",
                    "severity": "SEV2",
                    "summary": "Canary leaked DB connections during checkout load test",
                    "resolution": "Rolled back the canary and restarted the DB to clear stale sessions.",
                }
            ],
            "database": [
                {
                    "id": "INC-2059",
                    "started_at": "2026-02-05 18:20",
                    "severity": "SEV3",
                    "summary": "Connection spikes caused by a batch job misconfiguration",
                    "resolution": "Stopped the offending caller; DB itself was healthy.",
                }
            ],
        },
        service_owners=owners,
        ticket=_make_ticket(
            "INC-2001",
            "SEV1",
            f"Multiple services are degraded after {leak} began leaking DB connections.",
            owners[leak]["team"],
        ),
    )


_HARD_SEEDS = [
    {
        "bug_service": "load-balancer",
        "bug_key": "health_check_port",
        "bug_wrong_value": "9999",
        "bug_fix_value": "8080",
    },
    {
        "bug_service": "load-balancer",
        "bug_key": "backend_timeout",
        "bug_wrong_value": "1",
        "bug_fix_value": "30000",
    },
    {
        "bug_service": "api-gateway",
        "bug_key": "upstream_host",
        "bug_wrong_value": "wrong-svc",
        "bug_fix_value": "user-service",
    },
]


def create_hard_scenario(seed: int = 0) -> dict:
    cfg = _HARD_SEEDS[seed % len(_HARD_SEEDS)]
    bug_svc = cfg["bug_service"]
    bug_key = cfg["bug_key"]
    bug_wrong = cfg["bug_wrong_value"]
    bug_fix = cfg["bug_fix_value"]

    services = _make_services()
    services["load-balancer"]["config"].update(
        {
            "health_check_path": "/internal/healthz",
            "drain_timeout_ms": "15000",
            "max_inflight_checks": "8",
        }
    )
    services["api-gateway"]["config"].update(
        {
            "user_route_timeout_ms": "2500",
            "route_user_cluster": "user-primary",
            "dns_cache_ttl_s": "30",
        }
    )
    services["auth-service"]["config"]["tls_mode"] = "strict"
    services["payment-service"]["config"]["retry_budget"] = "20"
    services[bug_svc]["config"][bug_key] = bug_wrong

    degraded_metrics = {
        "api-gateway": {"cpu": 38, "memory": 46, "latency_p99": 2800, "error_rate": 27.0, "connections": 48},
        "auth-service": {"cpu": 29, "memory": 43, "latency_p99": 2100, "error_rate": 18.0, "connections": 44},
        "user-service": {"cpu": 35, "memory": 49, "latency_p99": 3200, "error_rate": 24.0, "connections": 52},
        "payment-service": {"cpu": 33, "memory": 47, "latency_p99": 2900, "error_rate": 22.0, "connections": 40},
    }
    for svc, metrics in degraded_metrics.items():
        services[svc]["status"] = "degraded"
        services[svc]["metrics"] = dict(metrics)

    services["message-queue"]["metrics"]["cpu"] = 82
    services["auth-service"]["config"]["ssl_cert_expiry_days"] = "30"

    if seed == 0:
        logs = {
            "load-balancer": [
                "[13:29:00] INFO  | Edge config bundle rollout started",
                "[13:30:00] INFO  | Config update applied: health_check_port changed from 8080 to 9999",
                "[13:30:10] WARN  | Health check to api-gateway:9999 - connection refused",
                "[13:30:10] WARN  | Health check to auth-service:9999 - connection refused",
                "[13:30:40] INFO  | 0/4 backends currently healthy - all traffic is queueing at the edge",
                "[13:36:20] WARN  | Direct probes on 8080 still succeed for all backends",
            ],
            "api-gateway": [
                "[13:30:30] WARN  | Traffic dropped suddenly - edge routing issue?",
                "[13:35:00] ERROR | Error rate elevated - intermittent availability",
                "[13:36:10] WARN  | Dashboard annotation: checkout traffic failing faster than auth traffic",
            ],
        }
    elif seed == 1:
        logs = {
            "load-balancer": [
                "[13:29:00] INFO  | Edge config bundle rollout started",
                "[13:30:00] INFO  | Config update applied: backend_timeout changed from 30000ms to 1ms",
                "[13:30:05] WARN  | Health check to api-gateway: TIMEOUT (1ms)",
                "[13:30:05] WARN  | Health check to auth-service: TIMEOUT (1ms)",
                "[13:35:00] INFO  | 0/4 backends passing health check - timeout is too aggressive",
                "[13:36:20] WARN  | Direct probes succeed when health checks are run with sane timeouts",
            ],
            "api-gateway": [
                "[13:30:30] WARN  | Traffic dropped suddenly - edge routing issue?",
                "[13:35:00] ERROR | Error rate elevated - intermittent availability",
                "[13:36:10] WARN  | Dashboard annotation: checkout traffic failing faster than auth traffic",
            ],
        }
    else:
        logs = {
            "api-gateway": [
                "[13:29:00] INFO  | Route-map hotfix rollout started",
                "[13:30:00] INFO  | Config update applied: upstream_host changed to 'wrong-svc'",
                "[13:30:05] ERROR | DNS lookup failed for host 'wrong-svc'",
                "[13:30:10] ERROR | Upstream 'wrong-svc' not found - returning 502",
                "[13:35:00] ERROR | Circuit breaker OPEN for user-service route only",
                "[13:36:40] WARN  | auth and payment routes still respond; user route is the isolated failure",
            ],
            "load-balancer": [
                "[13:30:20] INFO  | Edge listeners healthy; no backend drain event detected",
                "[13:35:10] INFO  | Health checks on backends are stable from the edge point of view",
            ],
        }

    logs["auth-service"] = [
        "[13:28:00] WARN  | SSL certificate expires in 30 days - consider renewal",
        "[13:35:00] WARN  | Error rate elevated as a downstream symptom",
    ]
    logs["message-queue"] = [
        "[13:00:00] INFO  | Scheduled batch job started: daily-report-generation",
        "[13:30:00] INFO  | Batch processing: 90000/120000 records - CPU at 82%",
        "[13:35:01] INFO  | NOTE: High CPU is expected during the daily batch window",
    ]
    logs["payment-service"] = [
        "[13:34:20] WARN  | Payment callbacks slowed after upstream health flapped",
        "[13:36:00] INFO  | No local deploys in the last 6 hours",
    ]
    logs["user-service"] = [
        "[13:33:10] WARN  | User read traffic intermittently unavailable",
        "[13:35:40] ERROR | Elevated 5xxs traced to an upstream dependency path",
    ]
    logs["database"] = ["[13:30:00] INFO  | Database operating normally"]
    logs["redis-cache"] = ["[13:30:00] INFO  | Cache hit rate stable"]

    alerts = [
        {
            "id": "ALT-3001",
            "severity": "CRITICAL",
            "service": "api-gateway",
            "message": "502 error rate > 25% - multiple upstreams returning errors",
            "triggered_at": "13:35:00",
            "status": "firing",
        },
        {
            "id": "ALT-3002",
            "severity": "HIGH",
            "service": "auth-service",
            "message": "SSL certificate warning plus elevated error rate",
            "triggered_at": "13:33:00",
            "status": "firing",
        },
        {
            "id": "ALT-3003",
            "severity": "HIGH",
            "service": "payment-service",
            "message": "Payment timeouts - elevated failure rate",
            "triggered_at": "13:33:00",
            "status": "firing",
        },
        {
            "id": "ALT-3004",
            "severity": "MEDIUM",
            "service": "message-queue",
            "message": "CPU usage at 82% - exceeds warning threshold",
            "triggered_at": "13:30:00",
            "status": "firing",
        },
    ]

    owners = _make_service_owners()
    owners["auth-service"]["hint"] = "SSL warning is informational today; do not treat it as the primary outage."
    owners["message-queue"]["hint"] = "Batch CPU is expected unless queue latency is also rising."
    if bug_svc == "load-balancer":
        owners["load-balancer"]["hint"] = "Edge-platform owns the only incident-window change that matches the outage start."
    else:
        owners["api-gateway"]["hint"] = "Traffic-platform owns the only route-map change that matches the outage start."

    payload = {
        "services": services,
        "logs": logs,
        "alerts": alerts,
        "bug_service": bug_svc,
        "bug_key": bug_key,
        "bug_wrong_value": bug_wrong,
        "bug_fix_value": bug_fix,
        "description": (
            "MAJOR INCIDENT - CASCADING FAILURES\n"
            "Multiple services are degraded and the system is generating a mix of real signals and operational noise.\n"
            "Be methodical: review alerts, recent changes, and service evidence before applying a fix.\n\n"
            f"{COMMON_TOOL_LIST}"
        ),
    }

    if seed == 0:
        dashboard_summary = [
            "User-facing 5xxs climbed after an edge config bundle rollout at 13:29.",
            "All backend health checks are flapping while direct service metrics look mostly steady.",
            "Auth-service has a certificate warning, but TLS handshakes are still succeeding.",
            "Message-queue CPU is noisy because the daily report job is inside its expected window.",
        ]
        deploy_history = {
            "load-balancer": [
                {
                    "timestamp": "13:29",
                    "change_id": "CHG-3401",
                    "actor": "edge-platform",
                    "version": services["load-balancer"]["config"]["version"],
                    "status": "completed",
                    "summary": "Edge config bundle rollout for blue/green health-check tuning.",
                }
            ],
            "auth-service": [
                {
                    "timestamp": "11:40",
                    "change_id": "CHG-3396",
                    "actor": "identity-platform",
                    "version": services["auth-service"]["config"]["version"],
                    "status": "completed",
                    "summary": "Prepared a certificate renewal reminder; no runtime config change.",
                }
            ],
        }
        runbooks = {
            "cascading-5xx": {
                "title": "Investigate cascading user-facing 5xxs",
                "use_when": "Several services alert at once but only one recent change lines up with the outage start.",
                "steps": [
                    "Read alerts first and identify which component changed closest to the incident start.",
                    "Compare recent change history before restarting anything.",
                    "Inspect the owner team's config surface for health checks, timeouts, or route targets.",
                    "Verify all impacted user paths after the fix and update the ticket.",
                ],
                "escalation": "Escalate to the owning team of the most relevant recent change before paging downstream teams.",
            },
            "load-balancer": {
                "title": "Backends failing health checks after edge config drift",
                "use_when": "Backends look healthy in direct checks but are removed from rotation by the load balancer.",
                "steps": [
                    "Compare health-check port, path, and timeout values against the known-good baseline.",
                    "Review recent edge config changes for accidental drift.",
                    "Correct the health-check config and watch backends rejoin rotation.",
                    "Test all user-facing backends before resolving the incident.",
                ],
                "escalation": "Escalate to edge-platform if config correction does not restore healthy backends within 5 minutes.",
            },
        }
        recent_incidents = {
            "load-balancer": [
                {
                    "id": "INC-3188",
                    "started_at": "2026-03-11 07:40",
                    "severity": "SEV2",
                    "summary": "Backends drained after health-check port drift during canary prep",
                    "resolution": "Validated the edge config diff, restored the correct port, and verified all backends.",
                }
            ]
        }
    elif seed == 1:
        dashboard_summary = [
            "User-facing 5xxs climbed after an edge config bundle rollout at 13:29.",
            "All backend health checks time out instantly even though services respond to direct probes.",
            "Auth-service still has a certificate warning, but TLS handshakes are succeeding.",
            "Message-queue CPU is noisy because the daily report job is inside its expected window.",
        ]
        deploy_history = {
            "load-balancer": [
                {
                    "timestamp": "13:29",
                    "change_id": "CHG-3407",
                    "actor": "edge-platform",
                    "version": services["load-balancer"]["config"]["version"],
                    "status": "completed",
                    "summary": "Edge config bundle rollout to tighten backend health-check latency thresholds.",
                }
            ],
            "message-queue": [
                {
                    "timestamp": "12:58",
                    "change_id": "CHG-3405",
                    "actor": "async-systems",
                    "version": services["message-queue"]["config"]["version"],
                    "status": "completed",
                    "summary": "Daily report batch kickoff; expected CPU spike only.",
                }
            ],
        }
        runbooks = {
            "cascading-5xx": {
                "title": "Investigate cascading user-facing 5xxs",
                "use_when": "Several services alert at once but only one recent change lines up with the outage start.",
                "steps": [
                    "Read alerts and compare the incident start to the last deploy window.",
                    "Check whether direct probes succeed while platform-managed health checks fail.",
                    "Inspect timeout and route settings on the owner team's config surface.",
                    "Verify all impacted backends and update the incident ticket.",
                ],
                "escalation": "Page edge-platform before downstream service owners when health checks fail uniformly.",
            },
            "load-balancer": {
                "title": "Backends timing out during load-balancer health checks",
                "use_when": "Every backend fails quickly even though services are otherwise healthy.",
                "steps": [
                    "Check backend_timeout and other probe settings against known-good values.",
                    "Review edge change history for aggressive timeout tuning.",
                    "Correct timeout drift and confirm every backend re-enters rotation.",
                ],
                "escalation": "Escalate to edge-platform if all backends still time out after the config fix.",
            },
        }
        recent_incidents = {
            "load-balancer": [
                {
                    "id": "INC-3204",
                    "started_at": "2026-03-18 10:15",
                    "severity": "SEV2",
                    "summary": "Probe timeout tuned too low during an edge drill",
                    "resolution": "Restored the default timeout and verified backend recovery from the dashboard.",
                }
            ]
        }
    else:
        dashboard_summary = [
            "User-checkout traffic is failing while auth and payment routes mostly still answer.",
            "Route-map hotfix rolled out on api-gateway at 13:29, immediately before the outage.",
            "Auth-service certificate warning is noisy but handshakes are still succeeding.",
            "Message-queue CPU is elevated because the daily report job is inside its normal batch window.",
        ]
        deploy_history = {
            "api-gateway": [
                {
                    "timestamp": "13:29",
                    "change_id": "CHG-3412",
                    "actor": "traffic-platform",
                    "version": services["api-gateway"]["config"]["version"],
                    "status": "completed",
                    "summary": "Route-map hotfix for user traffic targeting a new upstream alias.",
                }
            ],
            "auth-service": [
                {
                    "timestamp": "11:40",
                    "change_id": "CHG-3396",
                    "actor": "identity-platform",
                    "version": services["auth-service"]["config"]["version"],
                    "status": "completed",
                    "summary": "Prepared a certificate renewal reminder; no runtime config change.",
                }
            ],
        }
        runbooks = {
            "cascading-5xx": {
                "title": "Investigate cascading user-facing 5xxs",
                "use_when": "One user journey fails while several secondary alerts create noise.",
                "steps": [
                    "Correlate the failing user path with the most recent routing or config change.",
                    "Inspect the gateway route target before rolling back healthy downstream services.",
                    "Fix the bad route target, retest every impacted backend, and update the ticket.",
                ],
                "escalation": "Escalate to traffic-platform first when only one routed user path fails after a route change.",
            },
            "api-gateway": {
                "title": "Recover a broken upstream route in api-gateway",
                "use_when": "A single route family returns 502s after a gateway config change.",
                "steps": [
                    "Check recent deploy history for route-map or upstream changes.",
                    "Inspect the configured upstream host and compare it to the intended service.",
                    "Correct the route target and verify every impacted path.",
                ],
                "escalation": "Escalate to traffic-platform if the route fix does not restore traffic within 5 minutes.",
            },
        }
        recent_incidents = {
            "api-gateway": [
                {
                    "id": "INC-3216",
                    "started_at": "2026-03-21 14:20",
                    "severity": "SEV2",
                    "summary": "Gateway user route pointed at a retired alias after a hotfix",
                    "resolution": "Compared the route-map diff, restored the expected upstream host, and validated the user path.",
                }
            ]
        }

    dashboard_services = {
        "api-gateway": ["checkout 5xx rate above 25%", "error budget burn: critical"],
        "auth-service": ["TLS warning present, but current handshakes succeed", "error rate elevated as a downstream symptom"],
        "message-queue": ["CPU at 82% during the known batch window", "queue latency is stable; likely not customer-facing"],
        bug_svc: [f"recent change touched {bug_key}", "this component changed inside the incident window"],
    }
    return _attach_context(
        payload,
        dashboard_summary=dashboard_summary,
        dashboard_services=dashboard_services,
        deploy_history=deploy_history,
        runbooks=runbooks,
        recent_incidents=recent_incidents,
        service_owners=owners,
        ticket=_make_ticket(
            "INC-3001",
            "SEV1",
            f"Cascading 5xx incident caused by recent config drift on {bug_svc}.",
            owners[bug_svc]["team"],
        ),
    )


DIAGNOSTIC_CHECKS = {
    "connectivity": "Tests network connectivity and port availability",
    "disk": "Checks disk usage and IO performance",
    "memory": "Deep memory analysis including heap usage",
    "cpu": "CPU profiling and thread analysis",
    "dns": "DNS resolution tests",
    "ssl": "SSL certificate validation and chain verification",
}
