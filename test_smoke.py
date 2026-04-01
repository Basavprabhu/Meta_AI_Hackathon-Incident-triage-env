"""Smoke test for all 3 tasks with optimal action sequences."""
import sys
sys.path.insert(0, ".")

from server.environment import IncidentTriageEnvironment
from openenv.core.env_server.mcp_types import CallToolAction


def run_optimal(task_name, steps):
    env = IncidentTriageEnvironment()
    obs = env.reset(task_name=task_name)
    print(f"\n=== {task_name.upper()} TASK ===")
    for i, (tool, args) in enumerate(steps, 1):
        obs = env.step(CallToolAction(tool_name=tool, arguments=args))
        grade = obs.metadata.get("grade", 0)
        print(f"  Step {i}: {tool}({args}) -> reward={obs.reward} done={obs.done} grade={grade}")
        if obs.done:
            break
    grade = obs.metadata.get("grade", 0)
    print(f"  FINAL GRADE: {grade}")
    return grade


# Easy
g1 = run_optimal("easy", [
    ("view_alerts", {}),
    ("check_logs", {"name": "user-service"}),
    ("check_metrics", {"name": "user-service"}),
    ("restart_service", {"name": "user-service"}),
    ("test_service", {"name": "user-service"}),
])

# Medium
g2 = run_optimal("medium", [
    ("view_alerts", {}),
    ("check_metrics", {"name": "database"}),
    ("check_logs", {"name": "payment-service"}),
    ("check_logs", {"name": "database"}),
    ("run_diagnostic", {"name": "database", "check": "connectivity"}),
    ("rollback_service", {"name": "payment-service"}),
    ("update_config", {"name": "database", "key": "max_connections", "value": "150"}),
    ("restart_service", {"name": "database"}),
    ("test_service", {"name": "payment-service"}),
    ("test_service", {"name": "user-service"}),
])

# Hard
g3 = run_optimal("hard", [
    ("view_alerts", {}),
    ("check_service", {"name": "api-gateway"}),
    ("check_logs", {"name": "auth-service"}),
    ("run_diagnostic", {"name": "auth-service", "check": "ssl"}),
    ("check_logs", {"name": "message-queue"}),
    ("check_logs", {"name": "load-balancer"}),
    ("check_config", {"name": "load-balancer"}),
    ("update_config", {"name": "load-balancer", "key": "health_check_port", "value": "8080"}),
    ("test_service", {"name": "api-gateway"}),
    ("test_service", {"name": "auth-service"}),
    ("test_service", {"name": "user-service"}),
    ("test_service", {"name": "payment-service"}),
])

print(f"\n{'='*50}")
print(f"  Easy:   {g1:.2f} {'PASS' if g1 >= 0.9 else 'FAIL'}")
print(f"  Medium: {g2:.2f} {'PASS' if g2 >= 0.7 else 'FAIL'}")
print(f"  Hard:   {g3:.2f} {'PASS' if g3 >= 0.7 else 'FAIL'}")
print(f"{'='*50}")

assert g1 >= 0.9, f"Easy grade too low: {g1}"
assert g2 >= 0.7, f"Medium grade too low: {g2}"
assert g3 >= 0.7, f"Hard grade too low: {g3}"
print("\nALL ASSERTIONS PASSED")
