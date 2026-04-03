"""
Task 2: MEDIUM — Bad Deployment Causing DB Connection Leak

Seed variants:
  seed=0: payment-service v4.1.0-rc1 leaks → DB pool exhaustion (default)
  seed=1: auth-service v2.2.0-beta leaks → DB pool exhaustion
  seed=2: user-service v2.4.0-rc2 leaks → DB pool exhaustion

Optimal path: ~10 steps. Investigate → Rollback leaking service → Fix DB → Verify cascade recovery.
Max score: 1.0 | Max steps: 25

P3b fixes applied:
  - is_done() requires full cascade recovery (payment + cascading + db), not just payment verified
  - Cascade recovery confirmed by testing a dependent service
  - Penalties for wrong rollbacks flow through grade() immediately via Δgrade
"""

from tasks.base_task import BaseTask
from scenarios.data import create_medium_scenario, DIAGNOSTIC_CHECKS, HEALTHY_DEFAULTS


class MediumTask(BaseTask):
    max_steps = 25

    def setup(self) -> str:
        scenario = create_medium_scenario(seed=self.seed)
        self.world = scenario
        self._leak_service = scenario["leak_service"]      # the bad-deploy service
        self._dependent_services = scenario["dependent_services"]  # services affected by DB pool
        self.milestones = {
            "viewed_alerts": False,
            "identified_db_pool": False,           # Checked DB metrics/logs showing pool full
            "identified_leak_root": False,         # Checked leak service logs showing connection leak
            "rolled_back_leak_service": False,     # Rolled back the bad-deploy service
            "fixed_db_config": False,              # Updated DB max_connections
            "restarted_db": False,                 # Restarted database service
            "verified_leak_service": False,        # Tested leak service works
            "verified_cascading": False,           # Tested a dependent service works
        }
        self._wrong_rollbacks = 0
        return scenario["description"]

    def _process(self, tool_name: str, args: dict) -> tuple:
        reward = 0.0  # ignored — Δgrade used
        name = args.get("name", "")
        leak = self._leak_service

        if tool_name == "view_alerts":
            result = self._format_alerts()
            self.milestones["viewed_alerts"] = True

        elif tool_name == "check_service":
            result = self._format_service(name)

        elif tool_name == "check_logs":
            result = self._format_logs(name)
            if name == "database" and not self.milestones["identified_db_pool"]:
                self.milestones["identified_db_pool"] = True
            if name == leak and not self.milestones["identified_leak_root"]:
                self.milestones["identified_leak_root"] = True

        elif tool_name == "check_metrics":
            result = self._format_metrics(name)
            if name == "database" and not self.milestones["identified_db_pool"]:
                self.milestones["identified_db_pool"] = True

        elif tool_name == "check_config":
            result = self._format_config(name)

        elif tool_name == "update_config":
            key = args.get("key", "")
            value = args.get("value", "")
            if name in self.world["services"]:
                self.world["services"][name]["config"][key] = value
                result = f"Config updated: {name}.{key} = {value}"
                if name == "database" and key == "max_connections":
                    self.milestones["fixed_db_config"] = True
            else:
                result = f"ERROR: Unknown service '{name}'"

        elif tool_name == "restart_service":
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            elif name == "database":
                self.world["services"]["database"]["status"] = "healthy"
                self.world["services"]["database"]["metrics"] = dict(HEALTHY_DEFAULTS["database"])
                result = (
                    "✅ Service 'database' restarted successfully.\n"
                    "  Status: HEALTHY\n"
                    "  Connections: 30/100 (stale connections cleared)\n"
                    "  All connection pools reset."
                )
                self.milestones["restarted_db"] = True
                # If leak service already rolled back → cascade services recover
                if self.milestones["rolled_back_leak_service"]:
                    self._cascade_recovery()
            elif name in self._dependent_services:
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
            elif name == leak:
                # THE CORRECT FIX
                prev_version = self.world.get("previous_version", "4.0.2")
                self.world["services"][leak]["status"] = "healthy"
                self.world["services"][leak]["metrics"] = dict(HEALTHY_DEFAULTS[leak])
                self.world["services"][leak]["config"]["version"] = prev_version
                result = (
                    f"✅ Service '{leak}' rolled back to {prev_version}.\n"
                    f"  Status: HEALTHY\n"
                    f"  Connection pool leak fixed in {prev_version}.\n"
                    f"  Stale DB connections will clear over time.\n"
                    f"  Recommendation: Restart database to clear stale connections immediately."
                )
                self.milestones["rolled_back_leak_service"] = True
                # If DB already restarted, cascade recovery happens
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
                leak_count = 38 + max(0, self._step_count - 5) * 3  # DB connections grow over time
                result = (
                    f"=== DIAGNOSTIC: connectivity — database ===\n"
                    f"  Port 5432: OPEN\n"
                    f"  Connection pool: 100/100 (FULL)\n"
                    f"  Connections by source:\n"
                    f"    - {leak}: {leak_count} connections ⚠️ ABNORMAL\n"
                    f"    - user-service: 22 connections\n"
                    f"    - auth-service: 18 connections\n"
                    f"    - api-gateway: 12 connections\n"
                    f"    - other: 8 connections\n"
                    f"  ⚠️ {leak} has {leak_count // 15}x expected connections — possible leak"
                )
                if not self.milestones["identified_db_pool"]:
                    self.milestones["identified_db_pool"] = True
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
                    if name == leak and self.milestones["rolled_back_leak_service"]:
                        self.milestones["verified_leak_service"] = True
                    elif name in self._dependent_services and not self.milestones["verified_cascading"]:
                        if self.world["services"][name]["status"] == "healthy":
                            self.milestones["verified_cascading"] = True
                else:
                    result = (
                        f"=== TEST: {name} ===\n"
                        f"  HTTP GET /{name}/health → 503 Service Unavailable\n"
                        f"  Status: ❌ {status.upper()}"
                    )
        else:
            result = self._handle_context_tool(tool_name, args)
            if result is None:
                result = f"ERROR: Unknown command '{tool_name}'"

        return result, reward

    def _cascade_recovery(self):
        """When root cause is fixed AND DB is restarted, dependent services recover."""
        for svc_name in self._dependent_services:
            svc = self.world["services"][svc_name]
            svc["status"] = "healthy"
            svc["metrics"] = dict(HEALTHY_DEFAULTS[svc_name])

    def _evolve_world(self, step_count: int) -> None:
        """
        P4: Dynamic world evolution.
        DB connections grow by 5 every step until DB crashes hard.
        This creates escalating urgency — delay makes the incident worse.
        """
        if self.milestones["rolled_back_leak_service"]:
            return  # Root cause fixed — no further degradation

        db = self.world["services"].get("database", {})
        if db.get("status") in ("down",):
            return  # Already crashed

        # Grow DB connections ~5 per step
        current_conns = db.get("metrics", {}).get("connections", 100)
        if current_conns >= 100:
            # DB is at max connections — start hard-failing
            if step_count >= 15 and db.get("status") != "down":
                db["status"] = "down"
                db["metrics"]["error_rate"] = 100.0
                db["metrics"]["latency_p99"] = 0
                db["metrics"]["connections"] = 100
                # Update alert
                self.world["alerts"] = [
                    a for a in self.world.get("alerts", [])
                    if a["service"] != "database"
                ]
                self.world["alerts"].append({
                    "id": "ALT-2004",
                    "severity": "CRITICAL",
                    "service": "database",
                    "message": "Database CRASHED — too many connections, all new requests rejected",
                    "triggered_at": f"14:{15 + step_count:02d}:00",
                    "status": "firing",
                })
        else:
            # Still degraded — connections growing
            new_conns = min(100, current_conns + 5)
            db["metrics"]["connections"] = new_conns

    def _raw_grade(self) -> float:
        """Unclamped grade for Δ-reward computation."""
        score = 0.0
        if self.milestones["viewed_alerts"]:
            score += 0.05
        if self.milestones["identified_db_pool"]:
            score += 0.10
        if self.milestones["identified_leak_root"]:
            score += 0.15
        if self.milestones["rolled_back_leak_service"]:
            score += 0.25
        if self.milestones["fixed_db_config"]:
            score += 0.05
        if self.milestones["restarted_db"]:
            score += 0.05
        if self.milestones["verified_leak_service"]:
            score += 0.10
        if self.milestones["verified_cascading"]:
            score += 0.10
        essential = ("rolled_back_leak_service", "restarted_db", "verified_leak_service", "verified_cascading")
        if all(self.milestones[m] for m in essential) and self._step_count <= 15:
            score += 0.05
        if self.milestones["identified_db_pool"] and self.milestones["identified_leak_root"]:
            score += 0.10
        score -= self.penalties
        return score

    def grade(self) -> float:
        return max(0.0, min(1.0, self._raw_grade()))

    def is_done(self) -> bool:
        """
        P3b fix: Task only ends when full cascade is resolved.
        Must verify the leak service AND at least one dependent service AND db restarted.
        """
        full_recovery = (
            self.milestones["verified_leak_service"]
            and self.milestones["verified_cascading"]
            and self.milestones["restarted_db"]
        )
        return full_recovery or self._step_count >= self.max_steps
