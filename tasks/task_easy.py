"""
Task 1: EASY — Service Down (Out of Memory)

Seed variants:
  seed=0: user-service OOM (default)
  seed=1: auth-service OOM
  seed=2: payment-service OOM

Optimal path: view_alerts → check_logs → check_metrics → restart → test (5 steps)
Max score: 1.0 | Max steps: 15
"""

from tasks.base_task import BaseTask
from scenarios.data import create_easy_scenario, DIAGNOSTIC_CHECKS, HEALTHY_DEFAULTS


class EasyTask(BaseTask):
    max_steps = 15

    def setup(self) -> str:
        scenario = create_easy_scenario(seed=self.seed)
        self.world = scenario
        self._target_service = scenario["target_service"]  # varies by seed
        self.milestones = {
            "viewed_alerts": False,
            "checked_target_logs": False,
            "checked_target_metrics": False,
            "restarted_target_service": False,
            "verified_fix": False,
        }
        return scenario["description"]

    def _process(self, tool_name: str, args: dict) -> tuple:
        reward = 0.0  # ignored — Δgrade is used instead
        name = args.get("name", "")
        target = self._target_service

        if tool_name == "view_alerts":
            result = self._format_alerts()
            self.milestones["viewed_alerts"] = True

        elif tool_name == "check_service":
            result = self._format_service(name)

        elif tool_name == "check_logs":
            result = self._format_logs(name)
            if name == target:
                self.milestones["checked_target_logs"] = True

        elif tool_name == "check_metrics":
            result = self._format_metrics(name)
            if name == target:
                self.milestones["checked_target_metrics"] = True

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
            if name == target:
                self.world["services"][target]["status"] = "healthy"
                self.world["services"][target]["metrics"] = dict(HEALTHY_DEFAULTS[target])
                result = (
                    f"✅ Service '{target}' restarted successfully.\n"
                    f"  Status: HEALTHY\n"
                    f"  Memory cleared. Service responding to requests."
                )
                self.milestones["restarted_target_service"] = True
            elif name in self.world["services"]:
                result = (
                    f"Service '{name}' restarted.\n"
                    f"  Status: {self.world['services'][name]['status'].upper()}\n"
                    f"  Note: This service was already healthy — unnecessary restart."
                )
                self.penalties += 0.10  # Penalise wrong restart immediately
            else:
                result = f"ERROR: Unknown service '{name}'"

        elif tool_name == "rollback_service":
            if name in self.world["services"]:
                result = f"Service '{name}' rollback attempted. No recent deployments found — no changes made."
                if name != target:
                    self.penalties += 0.05
            else:
                result = f"ERROR: Unknown service '{name}'"

        elif tool_name == "run_diagnostic":
            check = args.get("check", "")
            if check not in DIAGNOSTIC_CHECKS:
                result = f"ERROR: Unknown diagnostic '{check}'. Available: {', '.join(DIAGNOSTIC_CHECKS.keys())}"
            elif name == target and check == "memory":
                result = (
                    f"=== DIAGNOSTIC: memory — {target} ===\n"
                    f"  Heap analysis: FAILED (service is down)\n"
                    f"  Last known heap usage: 512MB / 512MB (100%)\n"
                    f"  Top memory consumers:\n"
                    f"    - RequestBuffer pool: 340MB (66%)\n"
                    f"    - Session cache: 120MB (23%)\n"
                    f"  Recommendation: Restart service to clear heap"
                )
                self.milestones["checked_target_metrics"] = True  # memory diag counts as metrics check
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
                    if name == target and self.milestones["restarted_target_service"]:
                        self.milestones["verified_fix"] = True
                else:
                    result = (
                        f"=== TEST: {name} ===\n"
                        f"  HTTP GET /{name}/health → 503 Service Unavailable\n"
                        f"  Status: ❌ {status.upper()} — service is NOT responding"
                    )
        else:
            result = self._handle_context_tool(tool_name, args)
            if result is None:
                result = f"ERROR: Unknown command '{tool_name}'"

        return result, reward

    def _evolve_world(self, step_count: int) -> None:
        """
        P4: Dynamic world evolution.
        If the target service is not restarted within 10 steps,
        memory pressure spreads to a dependent service (simulates OOM cascade).
        """
        if self.milestones["restarted_target_service"]:
            return  # Already fixed — no degradation

        target = self._target_service
        # Cascade mapping: which service degrades if target stays down
        cascade_map = {
            "user-service":    "api-gateway",
            "auth-service":    "api-gateway",
            "payment-service": "database",
        }
        cascade_svc = cascade_map.get(target)

        if cascade_svc and step_count >= 10:
            svc = self.world["services"].get(cascade_svc, {})
            if svc.get("status") == "healthy":
                # Cascade: the dependent service starts degrading
                svc["status"] = "degraded"
                svc["metrics"]["error_rate"] = 18.5
                svc["metrics"]["latency_p99"] = 5000
                # Add a warning log entry
                logs = self.world.get("logs", {})
                cascade_logs = logs.get(cascade_svc, [])
                cascade_logs.append(
                    f"[14:30:00] ERROR | Dependency {target} has been down. Error rate rising."
                )
                logs[cascade_svc] = cascade_logs
                # Update alert
                self.world["alerts"] = [
                    a for a in self.world.get("alerts", [])
                    if a["service"] != cascade_svc
                ]
                self.world["alerts"].append({
                    "id": "ALT-1002",
                    "severity": "HIGH",
                    "service": cascade_svc,
                    "message": f"Service degrading — dependency {target} has been down too long",
                    "triggered_at": "14:30:00",
                    "status": "firing",
                })

    def _raw_grade(self) -> float:
        """Unclamped grade for Δ-reward computation."""
        score = 0.0
        if self.milestones["viewed_alerts"]:
            score += 0.10
        if self.milestones["checked_target_logs"]:
            score += 0.10
        if self.milestones["checked_target_metrics"]:
            score += 0.10
        if self.milestones["restarted_target_service"]:
            score += 0.40
        if self.milestones["verified_fix"]:
            score += 0.20
        if all(self.milestones.values()) and self._step_count <= 8:
            score += 0.10
        score -= self.penalties
        return score

    def grade(self) -> float:
        return max(0.0, min(1.0, self._raw_grade()))

    def is_done(self) -> bool:
        if self.milestones["verified_fix"]:
            return True
        return self._step_count >= self.max_steps
