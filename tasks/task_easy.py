"""
Task 1: EASY — Service Down (Out of Memory)

Scenario: user-service crashed due to OutOfMemoryError. Single root cause.
Optimal path: view_alerts → check_logs → check_metrics → restart → test (5 steps)
Max score: 1.0 | Max steps: 15
"""

from tasks.base_task import BaseTask
from scenarios.data import create_easy_scenario, DIAGNOSTIC_CHECKS


class EasyTask(BaseTask):
    max_steps = 15

    def setup(self) -> str:
        scenario = create_easy_scenario()
        self.world = scenario
        self.milestones = {
            "viewed_alerts": False,
            "checked_user_logs": False,
            "checked_user_metrics": False,
            "restarted_user_service": False,
            "verified_fix": False,
        }
        return scenario["description"]

    def _process(self, tool_name: str, args: dict) -> tuple:
        reward = 0.0
        name = args.get("name", "")

        if tool_name == "view_alerts":
            result = self._format_alerts()
            if not self.milestones["viewed_alerts"]:
                self.milestones["viewed_alerts"] = True
                reward = 0.10

        elif tool_name == "check_service":
            result = self._format_service(name)

        elif tool_name == "check_logs":
            result = self._format_logs(name)
            if name == "user-service" and not self.milestones["checked_user_logs"]:
                self.milestones["checked_user_logs"] = True
                reward = 0.10

        elif tool_name == "check_metrics":
            result = self._format_metrics(name)
            if name == "user-service" and not self.milestones["checked_user_metrics"]:
                self.milestones["checked_user_metrics"] = True
                reward = 0.10

        elif tool_name == "check_config":
            result = self._format_config(name)

        elif tool_name == "update_config":
            key = args.get("key", "")
            value = args.get("value", "")
            if name in self.world["services"]:
                self.world["services"][name]["config"][key] = value
                result = f"Config updated: {name}.{key} = {value}"
            else:
                result = f"ERROR: Unknown service '{name}'"

        elif tool_name == "restart_service":
            if name == "user-service":
                self.world["services"]["user-service"]["status"] = "healthy"
                self.world["services"]["user-service"]["metrics"] = {
                    "cpu": 15, "memory": 30, "latency_p99": 25,
                    "error_rate": 0.0, "connections": 50,
                }
                result = (
                    "✅ Service 'user-service' restarted successfully.\n"
                    "  Status: HEALTHY\n"
                    "  Memory: 30% (was 99% before restart)\n"
                    "  Note: Heap cleared. Service responding to requests."
                )
                if not self.milestones["restarted_user_service"]:
                    self.milestones["restarted_user_service"] = True
                    reward = 0.40
            elif name in self.world["services"]:
                result = (
                    f"Service '{name}' restarted.\n"
                    f"  Status: {self.world['services'][name]['status'].upper()}\n"
                    f"  Note: This service was already healthy."
                )
                self.penalties += 0.05  # Penalty for restarting wrong service
            else:
                result = f"ERROR: Unknown service '{name}'"

        elif tool_name == "rollback_service":
            if name in self.world["services"]:
                result = f"Service '{name}' rolled back to previous version. No deployment changes detected — rollback had no effect."
            else:
                result = f"ERROR: Unknown service '{name}'"

        elif tool_name == "run_diagnostic":
            check = args.get("check", "")
            if check not in DIAGNOSTIC_CHECKS:
                result = f"ERROR: Unknown diagnostic '{check}'. Available: {', '.join(DIAGNOSTIC_CHECKS.keys())}"
            elif name == "user-service" and check == "memory":
                result = (
                    "=== DIAGNOSTIC: memory — user-service ===\n"
                    "  Heap analysis: FAILED (service is down)\n"
                    "  Last known heap usage: 512MB / 512MB (100%)\n"
                    "  Top memory consumers:\n"
                    "    - RequestBuffer pool: 340MB (66%)\n"
                    "    - Session cache: 120MB (23%)\n"
                    "  Recommendation: Restart service to clear heap"
                )
            elif name in self.world["services"]:
                result = f"=== DIAGNOSTIC: {check} — {name} ===\n  Result: ALL CHECKS PASSED\n  No issues detected."
            else:
                result = f"ERROR: Unknown service '{name}'"

        elif tool_name == "test_service":
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            else:
                status = self.world["services"][name]["status"]
                if status == "healthy":
                    result = (
                        f"=== TEST: {name} ===\n"
                        f"  HTTP GET /{name}/health → 200 OK (12ms)\n"
                        f"  Status: ✅ HEALTHY — service is responding normally"
                    )
                    if (
                        name == "user-service"
                        and self.milestones["restarted_user_service"]
                        and not self.milestones["verified_fix"]
                    ):
                        self.milestones["verified_fix"] = True
                        reward = 0.20
                else:
                    result = (
                        f"=== TEST: {name} ===\n"
                        f"  HTTP GET /{name}/health → 503 Service Unavailable\n"
                        f"  Status: ❌ {status.upper()} — service is NOT responding"
                    )
        else:
            result = f"ERROR: Unknown command '{tool_name}'"

        return result, reward

    def grade(self) -> float:
        score = 0.0
        if self.milestones["viewed_alerts"]:
            score += 0.10
        if self.milestones["checked_user_logs"]:
            score += 0.10
        if self.milestones["checked_user_metrics"]:
            score += 0.10
        if self.milestones["restarted_user_service"]:
            score += 0.40
        if self.milestones["verified_fix"]:
            score += 0.20

        # Time bonus: solved within 8 steps
        if all(self.milestones.values()) and len(self.actions_history) <= 8:
            score += 0.10

        score -= self.penalties
        return max(0.0, min(1.0, score))

    def is_done(self) -> bool:
        if self.milestones["verified_fix"]:
            return True
        return len(self.actions_history) >= self.max_steps
