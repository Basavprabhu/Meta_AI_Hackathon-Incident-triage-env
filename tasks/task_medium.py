"""
Task 2: MEDIUM — Bad Deployment Causing DB Connection Leak

Scenario: payment-service v4.1.0-rc1 has a DB connection leak → exhausts DB pool
→ cascading failures to user-service, auth-service, api-gateway.

Optimal path: ~10 steps. Rollback payment-service, fix DB, verify cascading recovery.
Max score: 1.0 | Max steps: 25
"""

from tasks.base_task import BaseTask
from scenarios.data import create_medium_scenario, DIAGNOSTIC_CHECKS


class MediumTask(BaseTask):
    max_steps = 25

    def setup(self) -> str:
        scenario = create_medium_scenario()
        self.world = scenario
        self.milestones = {
            "viewed_alerts": False,
            "identified_db_pool": False,           # Checked DB metrics/logs showing pool full
            "identified_payment_root": False,      # Checked payment-service logs showing leak
            "rolled_back_payment": False,           # Rolled back payment-service
            "fixed_db_config": False,               # Updated DB max_connections
            "restarted_db": False,                  # Restarted database service
            "verified_payment": False,              # Tested payment-service works
            "verified_cascading": False,            # Tested another dependent service works
        }
        self._wrong_rollbacks = 0
        return scenario["description"]

    def _process(self, tool_name: str, args: dict) -> tuple:
        reward = 0.0
        name = args.get("name", "")

        if tool_name == "view_alerts":
            result = self._format_alerts()
            if not self.milestones["viewed_alerts"]:
                self.milestones["viewed_alerts"] = True
                reward = 0.05

        elif tool_name == "check_service":
            result = self._format_service(name)

        elif tool_name == "check_logs":
            result = self._format_logs(name)
            # Checking DB logs reveals pool exhaustion
            if name == "database" and not self.milestones["identified_db_pool"]:
                self.milestones["identified_db_pool"] = True
                reward = 0.10
            # Checking payment-service logs reveals connection leak + bad deploy
            if name == "payment-service" and not self.milestones["identified_payment_root"]:
                self.milestones["identified_payment_root"] = True
                reward = 0.15

        elif tool_name == "check_metrics":
            result = self._format_metrics(name)
            # Checking DB metrics also reveals pool issue
            if name == "database" and not self.milestones["identified_db_pool"]:
                self.milestones["identified_db_pool"] = True
                reward = 0.10

        elif tool_name == "check_config":
            result = self._format_config(name)

        elif tool_name == "update_config":
            key = args.get("key", "")
            value = args.get("value", "")
            if name in self.world["services"]:
                self.world["services"][name]["config"][key] = value
                result = f"Config updated: {name}.{key} = {value}"
                # Increasing DB max_connections is part of the fix
                if name == "database" and key == "max_connections":
                    if not self.milestones["fixed_db_config"]:
                        self.milestones["fixed_db_config"] = True
                        reward = 0.05
            else:
                result = f"ERROR: Unknown service '{name}'"

        elif tool_name == "restart_service":
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            elif name == "database":
                # Restarting DB clears stale connections
                self.world["services"]["database"]["status"] = "healthy"
                self.world["services"]["database"]["metrics"] = {
                    "cpu": 25, "memory": 48, "latency_p99": 6,
                    "error_rate": 0.0, "connections": 30,
                }
                result = (
                    "✅ Service 'database' restarted successfully.\n"
                    "  Status: HEALTHY\n"
                    "  Connections: 30/100 (stale connections cleared)\n"
                    "  All connection pools reset."
                )
                if not self.milestones["restarted_db"]:
                    self.milestones["restarted_db"] = True
                    reward = 0.05
                # If payment was already rolled back, cascading services recover
                if self.milestones["rolled_back_payment"]:
                    self._cascade_recovery()
            elif name in ("user-service", "auth-service", "api-gateway"):
                # Restarting these doesn't solve the root cause
                svc = self.world["services"][name]
                result = (
                    f"Service '{name}' restarted.\n"
                    f"  Status: {svc['status'].upper()}\n"
                    f"  Note: Service restarted but underlying DB connection issues persist."
                )
                self.penalties += 0.05
            else:
                svc = self.world["services"][name]
                result = f"Service '{name}' restarted. Status: {svc['status'].upper()}"

        elif tool_name == "rollback_service":
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            elif name == "payment-service":
                # THIS IS THE CORRECT FIX
                self.world["services"]["payment-service"]["config"]["version"] = "4.0.2"
                self.world["services"]["payment-service"]["status"] = "healthy"
                self.world["services"]["payment-service"]["metrics"] = {
                    "cpu": 18, "memory": 38, "latency_p99": 55,
                    "error_rate": 0.0, "connections": 15,
                }
                result = (
                    "✅ Service 'payment-service' rolled back: v4.1.0-rc1 → v4.0.2\n"
                    "  Status: HEALTHY\n"
                    "  Connection pool: 15/15 (leak fixed in v4.0.2)\n"
                    "  Stale DB connections will clear over time.\n"
                    "  Recommendation: Restart database to clear stale connections."
                )
                if not self.milestones["rolled_back_payment"]:
                    self.milestones["rolled_back_payment"] = True
                    reward = 0.25
                # If DB was already restarted, cascading recovery happens
                if self.milestones["restarted_db"]:
                    self._cascade_recovery()
            else:
                result = f"Service '{name}' rolled back. No recent deployments found — no changes made."
                self._wrong_rollbacks += 1
                self.penalties += 0.10

        elif tool_name == "run_diagnostic":
            check = args.get("check", "")
            if check not in DIAGNOSTIC_CHECKS:
                result = f"ERROR: Unknown diagnostic '{check}'. Available: {', '.join(DIAGNOSTIC_CHECKS.keys())}"
            elif name == "database" and check == "connectivity":
                result = (
                    "=== DIAGNOSTIC: connectivity — database ===\n"
                    "  Port 5432: OPEN\n"
                    "  Connection pool: 100/100 (FULL)\n"
                    "  Connections by source:\n"
                    "    - payment-service (10.0.1.5): 38 connections ⚠️ ABNORMAL\n"
                    "    - user-service (10.0.1.3): 22 connections\n"
                    "    - auth-service (10.0.1.2): 18 connections\n"
                    "    - api-gateway (10.0.1.1): 12 connections\n"
                    "    - other: 10 connections\n"
                    "  ⚠️ payment-service has 2.5x expected connections — possible leak"
                )
                if not self.milestones["identified_db_pool"]:
                    self.milestones["identified_db_pool"] = True
                    reward = 0.10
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
                        f"  HTTP GET /{name}/health → 200 OK\n"
                        f"  Status: ✅ HEALTHY"
                    )
                    if name == "payment-service" and self.milestones["rolled_back_payment"]:
                        if not self.milestones["verified_payment"]:
                            self.milestones["verified_payment"] = True
                            reward = 0.10
                    elif name in ("user-service", "auth-service") and not self.milestones["verified_cascading"]:
                        if self.world["services"][name]["status"] == "healthy":
                            self.milestones["verified_cascading"] = True
                            reward = 0.05
                else:
                    result = (
                        f"=== TEST: {name} ===\n"
                        f"  HTTP GET /{name}/health → 503 Service Unavailable\n"
                        f"  Status: ❌ {status.upper()}"
                    )
        else:
            result = f"ERROR: Unknown command '{tool_name}'"

        return result, reward

    def _cascade_recovery(self):
        """When root cause is fixed AND DB is restarted, dependent services recover."""
        for svc_name in ("user-service", "auth-service", "api-gateway"):
            svc = self.world["services"][svc_name]
            svc["status"] = "healthy"
            from scenarios.data import HEALTHY_DEFAULTS
            svc["metrics"] = dict(HEALTHY_DEFAULTS[svc_name])

    def grade(self) -> float:
        score = 0.0
        if self.milestones["viewed_alerts"]:
            score += 0.05
        if self.milestones["identified_db_pool"]:
            score += 0.10
        if self.milestones["identified_payment_root"]:
            score += 0.15
        if self.milestones["rolled_back_payment"]:
            score += 0.25
        if self.milestones["fixed_db_config"]:
            score += 0.05
        if self.milestones["restarted_db"]:
            score += 0.05
        if self.milestones["verified_payment"]:
            score += 0.10
        if self.milestones["verified_cascading"]:
            score += 0.05

        # Time bonus
        essential = ("rolled_back_payment", "restarted_db", "verified_payment")
        if all(self.milestones[m] for m in essential) and len(self.actions_history) <= 15:
            score += 0.10

        # Extra credit for thorough investigation
        if self.milestones["identified_db_pool"] and self.milestones["identified_payment_root"]:
            score += 0.10

        score -= self.penalties
        return max(0.0, min(1.0, score))

    def is_done(self) -> bool:
        if self.milestones["verified_payment"]:
            return True
        return len(self.actions_history) >= self.max_steps
