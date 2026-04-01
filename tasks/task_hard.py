"""
Task 3: HARD — Cascading Failure with Red Herrings

Scenario: Load balancer health check misconfigured (port 9999 instead of 8080).
This causes all backends to be repeatedly marked unhealthy, creating random failures.

RED HERRING 1: auth-service SSL cert warning (cert expires in 30 days — not the cause)
RED HERRING 2: message-queue high CPU (normal daily batch job)

The agent must NOT fix the red herrings and must find the load balancer misconfiguration.
Max score: 1.0 | Max steps: 35
"""

from tasks.base_task import BaseTask
from scenarios.data import create_hard_scenario, DIAGNOSTIC_CHECKS


class HardTask(BaseTask):
    max_steps = 35

    def setup(self) -> str:
        scenario = create_hard_scenario()
        self.world = scenario
        self.milestones = {
            "viewed_alerts": False,
            "investigated_3_services": False,
            "checked_lb_config": False,              # Inspected the load balancer config
            "identified_lb_issue": False,             # Found wrong health_check_port
            "fixed_lb_config": False,                 # Changed health_check_port to 8080
            "verified_2_services": False,             # Tested ≥2 services after fix
            "verified_all_services": False,           # Tested all 4 backend services
        }
        self._services_investigated = set()
        self._services_verified_after_fix = set()
        self._unnecessary_restarts = 0
        self._red_herring_fixes = 0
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
            if name in self.world["services"]:
                self._services_investigated.add(name)
                self._check_investigation_milestone()

        elif tool_name == "check_logs":
            result = self._format_logs(name)
            if name in self.world["services"]:
                self._services_investigated.add(name)
                self._check_investigation_milestone()

        elif tool_name == "check_metrics":
            result = self._format_metrics(name)
            if name in self.world["services"]:
                self._services_investigated.add(name)
                self._check_investigation_milestone()

        elif tool_name == "check_config":
            result = self._format_config(name)
            if name in self.world["services"]:
                self._services_investigated.add(name)
                self._check_investigation_milestone()
            # KEY MOMENT: checking load-balancer config reveals the wrong port
            if name == "load-balancer" and not self.milestones["checked_lb_config"]:
                self.milestones["checked_lb_config"] = True
                reward = 0.10
                # If agent has investigated enough, they might identify the issue
                if not self.milestones["identified_lb_issue"]:
                    self.milestones["identified_lb_issue"] = True
                    reward = 0.25  # Big reward for identifying root cause

        elif tool_name == "update_config":
            key = args.get("key", "")
            value = args.get("value", "")
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            else:
                self.world["services"][name]["config"][key] = value
                result = f"Config updated: {name}.{key} = {value}"

                # THE CORRECT FIX
                if name == "load-balancer" and key == "health_check_port" and value == "8080":
                    if not self.milestones["fixed_lb_config"]:
                        self.milestones["fixed_lb_config"] = True
                        reward = 0.25
                        # All services recover!
                        self._recover_all_services()
                        result = (
                            f"Config updated: load-balancer.health_check_port = 8080\n"
                            f"  ✅ Health checks now targeting correct port\n"
                            f"  ✅ Backends being re-checked...\n"
                            f"  ✅ api-gateway:8080 — HEALTHY\n"
                            f"  ✅ auth-service:8080 — HEALTHY\n"
                            f"  ✅ user-service:8080 — HEALTHY\n"
                            f"  ✅ payment-service:8080 — HEALTHY\n"
                            f"  All 4 backends restored to rotation."
                        )

                # RED HERRING: "fixing" SSL cert (penalized)
                elif name == "auth-service" and key == "ssl_cert_expiry_days":
                    self._red_herring_fixes += 1
                    self.penalties += 0.08
                    result = (
                        f"Config updated: auth-service.ssl_cert_expiry_days = {value}\n"
                        f"  Note: This config value is informational only.\n"
                        f"  The SSL cert warning is about an upcoming expiry (30 days),\n"
                        f"  not an active issue."
                    )

        elif tool_name == "restart_service":
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            else:
                svc = self.world["services"][name]
                if self.milestones["fixed_lb_config"]:
                    # After LB is fixed, restarts are fine
                    result = (
                        f"Service '{name}' restarted.\n"
                        f"  Status: HEALTHY"
                    )
                elif name == "load-balancer":
                    # Restarting LB doesn't help — config persists
                    result = (
                        f"Service 'load-balancer' restarted.\n"
                        f"  Status: HEALTHY\n"
                        f"  Note: Load balancer restarted with existing configuration.\n"
                        f"  Health checks still running on configured port."
                    )
                    self._unnecessary_restarts += 1
                    self.penalties += 0.05
                elif name in ("api-gateway", "auth-service", "user-service", "payment-service"):
                    # Restarting backends doesn't help — LB will remove them again
                    result = (
                        f"Service '{name}' restarted.\n"
                        f"  Status: HEALTHY (briefly)\n"
                        f"  ⚠️  Warning: After restart, service was marked healthy for ~10s\n"
                        f"  then removed from LB rotation again.\n"
                        f"  The load balancer keeps marking backends as unhealthy."
                    )
                    self._unnecessary_restarts += 1
                    self.penalties += 0.05
                else:
                    result = f"Service '{name}' restarted. Status: {svc['status'].upper()}"

        elif tool_name == "rollback_service":
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            else:
                result = f"Service '{name}' rolled back. No recent deployments found — no changes made."
                if name != "load-balancer":
                    self.penalties += 0.05

        elif tool_name == "run_diagnostic":
            check = args.get("check", "")
            if check not in DIAGNOSTIC_CHECKS:
                result = f"ERROR: Unknown diagnostic '{check}'. Available: {', '.join(DIAGNOSTIC_CHECKS.keys())}"
            elif name == "auth-service" and check == "ssl":
                result = (
                    "=== DIAGNOSTIC: ssl — auth-service ===\n"
                    "  Certificate: VALID ✅\n"
                    "  CN: auth.internal.svc\n"
                    "  Expiry: 2024-02-15 (30 days from now)\n"
                    "  Chain: Complete and valid\n"
                    "  TLS version: 1.3\n"
                    "  Result: Certificate is VALID. Warning is about upcoming expiry,\n"
                    "          not a current issue."
                )
                self._services_investigated.add(name)
                self._check_investigation_milestone()
            elif name == "message-queue" and check == "cpu":
                result = (
                    "=== DIAGNOSTIC: cpu — message-queue ===\n"
                    "  CPU usage: 82% (elevated)\n"
                    "  Top processes:\n"
                    "    - daily-report-generation: 78% CPU\n"
                    "    - rabbitmq-server: 4% CPU\n"
                    "  Analysis: High CPU is from scheduled batch job\n"
                    "            (daily-report-generation, runs 13:00-14:00).\n"
                    "            This is EXPECTED and not a problem."
                )
                self._services_investigated.add(name)
                self._check_investigation_milestone()
            elif name == "load-balancer" and check == "connectivity":
                result = (
                    "=== DIAGNOSTIC: connectivity — load-balancer ===\n"
                    "  Port 80: OPEN (LB listening)\n"
                    "  Backend health checks:\n"
                    "    - api-gateway:9999 — CONNECTION REFUSED ❌\n"
                    "    - auth-service:9999 — CONNECTION REFUSED ❌\n"
                    "    - user-service:9999 — CONNECTION REFUSED ❌\n"
                    "    - payment-service:9999 — CONNECTION REFUSED ❌\n"
                    "  ⚠️  All backends failing health check on port 9999\n"
                    "  ⚠️  No service listens on port 9999 — is this the correct port?"
                )
                if not self.milestones["identified_lb_issue"]:
                    self.milestones["identified_lb_issue"] = True
                    reward = 0.25
            elif name in self.world["services"]:
                result = f"=== DIAGNOSTIC: {check} — {name} ===\n  Result: ALL CHECKS PASSED\n  No issues detected."
                self._services_investigated.add(name)
                self._check_investigation_milestone()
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
                    if self.milestones["fixed_lb_config"]:
                        if name in ("api-gateway", "auth-service", "user-service", "payment-service"):
                            self._services_verified_after_fix.add(name)
                            if len(self._services_verified_after_fix) >= 2 and not self.milestones["verified_2_services"]:
                                self.milestones["verified_2_services"] = True
                                reward = 0.10
                            if len(self._services_verified_after_fix) >= 4 and not self.milestones["verified_all_services"]:
                                self.milestones["verified_all_services"] = True
                                reward = 0.05
                else:
                    result = (
                        f"=== TEST: {name} ===\n"
                        f"  HTTP GET /{name}/health → 503 Service Unavailable\n"
                        f"  Status: ❌ {status.upper()}\n"
                        f"  Note: Service appears to be intermittently removed from LB rotation."
                    )
        else:
            result = f"ERROR: Unknown command '{tool_name}'"

        return result, reward

    def _check_investigation_milestone(self):
        """Award milestone for investigating 3+ services."""
        if len(self._services_investigated) >= 3 and not self.milestones["investigated_3_services"]:
            self.milestones["investigated_3_services"] = True
            # Reward is given via grade(), not per-step

    def _recover_all_services(self):
        """All backend services recover after LB config is fixed."""
        from scenarios.data import HEALTHY_DEFAULTS
        for svc_name in ("api-gateway", "auth-service", "user-service", "payment-service"):
            self.world["services"][svc_name]["status"] = "healthy"
            self.world["services"][svc_name]["metrics"] = dict(HEALTHY_DEFAULTS[svc_name])

    def grade(self) -> float:
        score = 0.0

        # Investigation
        if self.milestones["viewed_alerts"]:
            score += 0.05
        if self.milestones["investigated_3_services"]:
            score += 0.05
        if self._unnecessary_restarts == 0 and len(self.actions_history) > 0:
            score += 0.10  # Bonus for NOT restarting unnecessarily

        # Diagnosis
        if self.milestones["checked_lb_config"]:
            score += 0.05
        if self.milestones["identified_lb_issue"]:
            score += 0.20

        # Fix
        if self.milestones["fixed_lb_config"]:
            score += 0.25

        # Verification
        if self.milestones["verified_2_services"]:
            score += 0.10
        if self.milestones["verified_all_services"]:
            score += 0.05

        # Time bonus
        if self.milestones["fixed_lb_config"] and len(self.actions_history) <= 20:
            score += 0.10

        # Red herring avoidance (already penalized, this is the "didn't fall for it" bonus)
        if self._red_herring_fixes == 0 and self.milestones["fixed_lb_config"]:
            score += 0.05

        score -= self.penalties
        return max(0.0, min(1.0, score))

    def is_done(self) -> bool:
        if self.milestones["verified_2_services"]:
            return True
        return len(self.actions_history) >= self.max_steps
