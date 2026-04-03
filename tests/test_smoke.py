"""High-level smoke checks across all three tasks."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.environment import IncidentTriageEnvironment
from server.models import IncidentAction


def _run_actions(task_name: str, seed: int, actions: list[tuple[str, dict]]) -> float:
    env = IncidentTriageEnvironment()
    try:
        obs = env.reset(task_name=task_name, seed=seed)
        for tool_name, arguments in actions:
            obs = env.step(IncidentAction(tool_name=tool_name, arguments=arguments))
            if obs.done:
                break
        return float(obs.metadata.grade)
    finally:
        env.close()


def test_easy_smoke():
    grade = _run_actions(
        "easy",
        0,
        [
            ("view_alerts", {}),
            ("check_logs", {"name": "user-service"}),
            ("check_metrics", {"name": "user-service"}),
            ("restart_service", {"name": "user-service"}),
            ("test_service", {"name": "user-service"}),
        ],
    )
    assert grade >= 0.85


def test_medium_smoke():
    grade = _run_actions(
        "medium",
        0,
        [
            ("view_alerts", {}),
            ("check_logs", {"name": "database"}),
            ("check_logs", {"name": "payment-service"}),
            ("rollback_service", {"name": "payment-service"}),
            ("update_config", {"name": "database", "key": "max_connections", "value": "150"}),
            ("restart_service", {"name": "database"}),
            ("test_service", {"name": "payment-service"}),
            ("test_service", {"name": "user-service"}),
        ],
    )
    assert grade >= 0.75


def test_hard_smoke():
    grade = _run_actions(
        "hard",
        0,
        [
            ("view_alerts", {}),
            ("view_dashboard", {}),
            ("check_service", {"name": "api-gateway"}),
            ("check_logs", {"name": "auth-service"}),
            ("check_metrics", {"name": "payment-service"}),
            ("view_deploy_history", {"name": "load-balancer"}),
            ("check_config", {"name": "load-balancer"}),
            ("update_config", {"name": "load-balancer", "key": "health_check_port", "value": "8080"}),
            ("update_ticket", {"status": "monitoring", "note": "Mitigated edge config drift and validating."}),
            ("test_service", {"name": "api-gateway"}),
            ("test_service", {"name": "auth-service"}),
            ("test_service", {"name": "user-service"}),
            ("test_service", {"name": "payment-service"}),
        ],
    )
    assert grade >= 0.80
