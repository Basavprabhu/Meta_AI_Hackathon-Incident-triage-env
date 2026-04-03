"""
Task 3: HARD — Cascading Failure with Red Herrings

Seed variants:
  seed=0: LB health_check_port = 9999 (should be 8080) — default
  seed=1: LB backend_timeout = 1ms (should be 30000ms) — backends timeout immediately
  seed=2: api-gateway upstream_host = 'wrong-svc' (should be 'user-service')

P3b fixes applied:
  - Root-cause milestone gated behind investigated_3_services + viewed_alerts
  - is_done() requires verified_all_services (all 4 backends), not just 2
  - Unnecessary restarts produce immediate negative step rewards via Δgrade

Max score: 1.0 | Max steps: 35
"""

from tasks.base_task import BaseTask
from scenarios.data import create_hard_scenario, DIAGNOSTIC_CHECKS, HEALTHY_DEFAULTS


class HardTask(BaseTask):
    max_steps = 35

    def setup(self) -> str:
        scenario = create_hard_scenario(seed=self.seed)
        self.world = scenario
        self._bug_service = scenario["bug_service"]        # where the config bug lives
        self._bug_key = scenario["bug_key"]                # config key that's wrong
        self._bug_fix_value = scenario["bug_fix_value"]    # correct value to set
        self._bug_wrong_value = scenario["bug_wrong_value"] # current wrong value
        self._backend_services = ["api-gateway", "auth-service", "user-service", "payment-service"]

        self.milestones = {
            "viewed_alerts": False,
            "investigated_3_services": False,
            "checked_bug_config": False,              # Inspected the bug service config
            "identified_root_cause": False,           # Found the wrong config value (gated!)
            "fixed_bug_config": False,                # Set the correct config value
            "verified_2_services": False,             # Tested ≥2 backends after fix
            "verified_all_services": False,           # Tested all 4 backend services
        }
        self._services_investigated = set()
        self._services_verified_after_fix = set()
        self._unnecessary_restarts = 0
        self._red_herring_fixes = 0
        return scenario["description"]

    def _process(self, tool_name: str, args: dict) -> tuple:
        reward = 0.0  # ignored — Δgrade used
        name = args.get("name", "")
        bug_svc = self._bug_service

        if tool_name == "view_alerts":
            result = self._format_alerts()
            self.milestones["viewed_alerts"] = True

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

            if name == bug_svc and not self.milestones["checked_bug_config"]:
                self.milestones["checked_bug_config"] = True
                # P3b: Big milestone only fires AFTER sufficient investigation breadth
                # (viewed alerts + investigated ≥3 services first)
                if (
                    self.milestones["investigated_3_services"]
                    and self.milestones["viewed_alerts"]
                    and not self.milestones["identified_root_cause"]
                ):
                    self.milestones["identified_root_cause"] = True
            elif (
                name == bug_svc
                and self.milestones["checked_bug_config"]
                and self.milestones["investigated_3_services"]
                and self.milestones["viewed_alerts"]
                and not self.milestones["identified_root_cause"]
            ):
                # Already checked config but investigation breadth just reached — award now
                self.milestones["identified_root_cause"] = True

        elif tool_name == "update_config":
            key = args.get("key", "")
            value = args.get("value", "")
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            else:
                self.world["services"][name]["config"][key] = value
                result = f"Config updated: {name}.{key} = {value}"

                # THE CORRECT FIX
                if name == bug_svc and key == self._bug_key and value == self._bug_fix_value:
                    if not self.milestones["fixed_bug_config"]:
                        self.milestones["fixed_bug_config"] = True
                        self._recover_all_services()
                        result = self._fix_success_message()

                # RED HERRING: fixing SSL cert expiry (penalised)
                elif name == "auth-service" and key == "ssl_cert_expiry_days":
                    self._red_herring_fixes += 1
                    self.penalties += 0.08
                    result = (
                        f"Config updated: auth-service.ssl_cert_expiry_days = {value}\n"
                        f"  Note: This config value is informational only.\n"
                        f"  The SSL cert warning is about an upcoming expiry (30 days),\n"
                        f"  not an active issue affecting service health."
                    )

                # Wrong fix on the bug service (wrong key or wrong value)
                elif name == bug_svc and key == self._bug_key and value != self._bug_fix_value:
                    self.penalties += 0.05
                    result = (
                        f"Config updated: {name}.{key} = {value}\n"
                        f"  ⚠️ Services are still failing health checks on configured port.\n"
                        f"  The value you set does not appear to be correct."
                    )

        elif tool_name == "restart_service":
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            else:
                svc = self.world["services"][name]
                if self.milestones["fixed_bug_config"]:
                    # After root cause fixed, restarts are harmless
                    result = f"Service '{name}' restarted.\n  Status: HEALTHY"
                elif name == bug_svc:
                    # Restarting the misconfigured service doesn't fix it — config persists
                    result = (
                        f"Service '{bug_svc}' restarted.\n"
                        f"  Status: HEALTHY\n"
                        f"  Note: Service restarted with existing configuration.\n"
                        f"  Backend health checks still running on configured settings."
                    )
                    self._unnecessary_restarts += 1
                    self.penalties += 0.05
                elif name in self._backend_services:
                    # Restarting backends doesn't help — they'll fail health checks again
                    result = (
                        f"Service '{name}' restarted.\n"
                        f"  Status: HEALTHY (briefly)\n"
                        f"  ⚠️  Warning: After restart, service was marked healthy for ~10s\n"
                        f"  then removed from rotation again.\n"
                        f"  The root cause is still active."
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
                if name != bug_svc:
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
                    "          not a current issue affecting availability."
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
            elif name == bug_svc and check == "connectivity":
                # Connectivity diagnostic reveals the health check issue
                wrong_val = self._bug_wrong_value
                fix_val = self._bug_fix_value
                result = self._connectivity_diagnostic_output()
                if not self.milestones["identified_root_cause"]:
                    # This is an alternate path to discover root cause
                    self.milestones["checked_bug_config"] = True
                    if self.milestones["investigated_3_services"] and self.milestones["viewed_alerts"]:
                        self.milestones["identified_root_cause"] = True
                self._services_investigated.add(name)
                self._check_investigation_milestone()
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
                    if self.milestones["fixed_bug_config"]:
                        if name in self._backend_services:
                            self._services_verified_after_fix.add(name)
                            n_verified = len(self._services_verified_after_fix)
                            if n_verified >= 2 and not self.milestones["verified_2_services"]:
                                self.milestones["verified_2_services"] = True
                            if n_verified >= 4 and not self.milestones["verified_all_services"]:
                                self.milestones["verified_all_services"] = True
                else:
                    result = (
                        f"=== TEST: {name} ===\n"
                        f"  HTTP GET /{name}/health → 503 Service Unavailable\n"
                        f"  Status: ❌ {status.upper()}\n"
                        f"  Note: Service appears to be intermittently removed from rotation."
                    )
        else:
            result = f"ERROR: Unknown command '{tool_name}'"

        return result, reward

    def _fix_success_message(self) -> str:
        """Generate a success message appropriate to the seed's bug type."""
        if self.seed == 0:
            return (
                f"Config updated: {self._bug_service}.{self._bug_key} = {self._bug_fix_value}\n"
                f"  ✅ Health checks now targeting correct port 8080\n"
                f"  ✅ Backends being re-checked...\n"
                f"  ✅ api-gateway:8080 — HEALTHY\n"
                f"  ✅ auth-service:8080 — HEALTHY\n"
                f"  ✅ user-service:8080 — HEALTHY\n"
                f"  ✅ payment-service:8080 — HEALTHY\n"
                f"  All 4 backends restored to rotation."
            )
        elif self.seed == 1:
            return (
                f"Config updated: {self._bug_service}.{self._bug_key} = {self._bug_fix_value}\n"
                f"  ✅ Backend timeout now set to 30000ms (was 1ms)\n"
                f"  ✅ Backends no longer timing out on health check\n"
                f"  ✅ All 4 backends responding within SLA\n"
                f"  ✅ Backends restored to rotation."
            )
        else:
            return (
                f"Config updated: {self._bug_service}.{self._bug_key} = {self._bug_fix_value}\n"
                f"  ✅ Upstream host corrected to 'user-service'\n"
                f"  ✅ api-gateway now routing user requests correctly\n"
                f"  ✅ Dependent services recovering\n"
                f"  ✅ Traffic routing restored."
            )

    def _connectivity_diagnostic_output(self) -> str:
        """Generate connectivity diagnostic output appropriate to the seed's bug."""
        if self.seed == 0:
            return (
                f"=== DIAGNOSTIC: connectivity — {self._bug_service} ===\n"
                f"  Port 80: OPEN (LB listening)\n"
                f"  Backend health checks:\n"
                f"    - api-gateway:{self._bug_wrong_value} — CONNECTION REFUSED ❌\n"
                f"    - auth-service:{self._bug_wrong_value} — CONNECTION REFUSED ❌\n"
                f"    - user-service:{self._bug_wrong_value} — CONNECTION REFUSED ❌\n"
                f"    - payment-service:{self._bug_wrong_value} — CONNECTION REFUSED ❌\n"
                f"  ⚠️  All backends failing health check on port {self._bug_wrong_value}\n"
                f"  ⚠️  No service listens on port {self._bug_wrong_value} — is this the correct port?"
            )
        elif self.seed == 1:
            return (
                f"=== DIAGNOSTIC: connectivity — {self._bug_service} ===\n"
                f"  Port 80: OPEN (LB listening)\n"
                f"  Backend health check timeout: {self._bug_wrong_value}ms\n"
                f"    - api-gateway: TIMEOUT after {self._bug_wrong_value}ms ❌\n"
                f"    - auth-service: TIMEOUT after {self._bug_wrong_value}ms ❌\n"
                f"    - user-service: TIMEOUT after {self._bug_wrong_value}ms ❌\n"
                f"    - payment-service: TIMEOUT after {self._bug_wrong_value}ms ❌\n"
                f"  ⚠️  All backends timing out — backend_timeout={self._bug_wrong_value}ms is impossibly short\n"
                f"  ⚠️  Typical health check response time is 5-50ms"
            )
        else:
            return (
                f"=== DIAGNOSTIC: connectivity — {self._bug_service} ===\n"
                f"  Upstream configuration: host={self._bug_wrong_value}\n"
                f"  Attempting to connect to host '{self._bug_wrong_value}'...\n"
                f"  ❌ DNS resolution FAILED for host '{self._bug_wrong_value}'\n"
                f"  ❌ No service found at '{self._bug_wrong_value}'\n"
                f"  ⚠️  Expected host appears to be 'user-service' — check upstream_host config"
            )

    def _check_investigation_milestone(self):
        """Award milestone for investigating 3+ distinct services."""
        if len(self._services_investigated) >= 3 and not self.milestones["investigated_3_services"]:
            self.milestones["investigated_3_services"] = True
            # Also check if root cause can now be unlocked (config already checked)
            if (
                self.milestones["checked_bug_config"]
                and self.milestones["viewed_alerts"]
                and not self.milestones["identified_root_cause"]
            ):
                self.milestones["identified_root_cause"] = True

    def _recover_all_services(self):
        """All backend services recover after the config bug is fixed."""
        for svc_name in self._backend_services:
            self.world["services"][svc_name]["status"] = "healthy"
            self.world["services"][svc_name]["metrics"] = dict(HEALTHY_DEFAULTS[svc_name])

    def _evolve_world(self, step_count: int) -> None:
        """
        P4: Dynamic world evolution.
        LB keeps cycling backends — each 5 steps without a fix, error rates worsen.
        """
        if self.milestones["fixed_bug_config"]:
            return  # Fixed — no degradation

        # Every 5 steps, bump error rates on all backend services
        if step_count % 5 == 0:
            for svc_name in self._backend_services:
                svc = self.world["services"].get(svc_name, {})
                if svc.get("status") == "degraded":
                    current_err = svc.get("metrics", {}).get("error_rate", 25.0)
                    svc["metrics"]["error_rate"] = min(95.0, current_err + 8.0)
                    svc["metrics"]["latency_p99"] = min(30000, svc["metrics"].get("latency_p99", 2000) + 500)

    def _raw_grade(self) -> float:
        """Unclamped grade for Δ-reward computation."""
        score = 0.0
        if self.milestones["viewed_alerts"]:
            score += 0.05
        if self.milestones["investigated_3_services"]:
            score += 0.05
        if self._unnecessary_restarts == 0 and self._step_count > 0:
            score += 0.10
        if self.milestones["checked_bug_config"]:
            score += 0.05
        if self.milestones["identified_root_cause"]:
            score += 0.20
        if self.milestones["fixed_bug_config"]:
            score += 0.25
        if self.milestones["verified_2_services"]:
            score += 0.10
        if self.milestones["verified_all_services"]:
            score += 0.05
        if self.milestones["fixed_bug_config"] and self._step_count <= 20:
            score += 0.10
        if self._red_herring_fixes == 0 and self.milestones["fixed_bug_config"]:
            score += 0.05
        score -= self.penalties
        return score

    def grade(self) -> float:
        return max(0.0, min(1.0, self._raw_grade()))

    def is_done(self) -> bool:
        """
        P3b fix: Task ends only when all 4 affected backends are verified.
        Not just 2 — a proper incident resolution verifies all affected paths.
        """
        return self.milestones["verified_all_services"] or self._step_count >= self.max_steps
