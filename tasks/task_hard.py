"""
Task 3: HARD - Cascading failure with operational noise.

Seed variants:
  seed=0: load-balancer.health_check_port is wrong
  seed=1: load-balancer.backend_timeout is impossibly short
  seed=2: api-gateway.upstream_host points at the wrong service

The hard task now expects a broader investigation:
  - review alerts and dashboard noise
  - inspect at least 3 services
  - review deploy/change evidence or ownership context
  - inspect the bug service config before applying a fix
  - verify all impacted backends, not just a subset
"""

from tasks.base_task import BaseTask
from scenarios.data import create_hard_scenario, DIAGNOSTIC_CHECKS, HEALTHY_DEFAULTS


class HardTask(BaseTask):
    max_steps = 35

    def setup(self) -> str:
        scenario = create_hard_scenario(seed=self.seed)
        self.world = scenario
        self._bug_service = scenario["bug_service"]
        self._bug_key = scenario["bug_key"]
        self._bug_fix_value = scenario["bug_fix_value"]
        self._bug_wrong_value = scenario["bug_wrong_value"]
        self._backend_services = [
            "api-gateway",
            "auth-service",
            "user-service",
            "payment-service",
        ]

        self.milestones = {
            "viewed_alerts": False,
            "checked_dashboard": False,
            "investigated_3_services": False,
            "reviewed_change_evidence": False,
            "checked_bug_config": False,
            "identified_root_cause": False,
            "fixed_bug_config": False,
            "verified_2_services": False,
            "verified_all_services": False,
            "documented_resolution": False,
        }
        self._services_investigated = set()
        self._services_verified_after_fix = set()
        self._unnecessary_restarts = 0
        self._red_herring_fixes = 0
        return scenario["description"]

    def _maybe_unlock_root_cause(self) -> None:
        """Unlock the root cause only after broad investigation and context review."""
        if (
            self.milestones["checked_bug_config"]
            and self.milestones["viewed_alerts"]
            and self.milestones["investigated_3_services"]
            and self.milestones["reviewed_change_evidence"]
            and not self.milestones["identified_root_cause"]
        ):
            self.milestones["identified_root_cause"] = True

    def _mark_change_evidence(self, name: str) -> None:
        """Mark that the agent reviewed operational evidence tied to the outage."""
        if name in {self._bug_service, "api-gateway", "load-balancer"}:
            self.milestones["reviewed_change_evidence"] = True
            self._maybe_unlock_root_cause()

    def _process(self, tool_name: str, args: dict) -> tuple:
        reward = 0.0
        name = args.get("name", "")
        bug_svc = self._bug_service

        if tool_name == "view_alerts":
            result = self._format_alerts()
            self.milestones["viewed_alerts"] = True

        elif tool_name == "view_dashboard":
            result = self._format_dashboard(args.get("name"))
            self.milestones["checked_dashboard"] = True

        elif tool_name == "view_deploy_history":
            result = self._format_deploy_history(name)
            self._mark_change_evidence(name)

        elif tool_name == "lookup_runbook":
            result = self._format_runbook(name)

        elif tool_name == "view_recent_incidents":
            result = self._format_recent_incidents(name)
            self._mark_change_evidence(name)

        elif tool_name == "check_ownership":
            result = self._format_ownership(name)
            self._mark_change_evidence(name)

        elif tool_name == "update_ticket":
            status = args.get("status", "")
            note = args.get("note", "")
            result = self._update_ticket(status=status, note=note)
            if self.milestones["fixed_bug_config"] and status in {"monitoring", "resolved"}:
                self.milestones["documented_resolution"] = True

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

            if name == bug_svc:
                self.milestones["checked_bug_config"] = True
                self._maybe_unlock_root_cause()

        elif tool_name == "update_config":
            key = args.get("key", "")
            value = args.get("value", "")
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            else:
                self.world["services"][name]["config"][key] = value
                result = f"Config updated: {name}.{key} = {value}"

                if name == bug_svc and key == self._bug_key and value == self._bug_fix_value:
                    if not self.milestones["fixed_bug_config"]:
                        self.milestones["fixed_bug_config"] = True
                        self._recover_all_services()
                        result = self._fix_success_message()

                elif name == "auth-service" and key == "ssl_cert_expiry_days":
                    self._red_herring_fixes += 1
                    self.penalties += 0.08
                    result = (
                        f"Config updated: auth-service.ssl_cert_expiry_days = {value}\n"
                        "  Note: This warning is informational only.\n"
                        "  The certificate is still valid today and is not the cause of the outage."
                    )

                elif name == bug_svc and key == self._bug_key and value != self._bug_fix_value:
                    self.penalties += 0.05
                    result = (
                        f"Config updated: {name}.{key} = {value}\n"
                        "  Services are still failing and the new value does not match the known-good configuration."
                    )

        elif tool_name == "restart_service":
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            else:
                svc = self.world["services"][name]
                if self.milestones["fixed_bug_config"]:
                    result = f"Service '{name}' restarted.\n  Status: HEALTHY"
                elif name == bug_svc:
                    result = (
                        f"Service '{bug_svc}' restarted.\n"
                        "  Status: HEALTHY\n"
                        "  Note: The service came back with the same configuration, so the incident is still active."
                    )
                    self._unnecessary_restarts += 1
                    self.penalties += 0.05
                elif name in self._backend_services:
                    result = (
                        f"Service '{name}' restarted.\n"
                        "  Status: HEALTHY (briefly)\n"
                        "  Warning: The service was removed from rotation again because the upstream configuration is still wrong."
                    )
                    self._unnecessary_restarts += 1
                    self.penalties += 0.05
                else:
                    result = f"Service '{name}' restarted. Status: {svc['status'].upper()}"

        elif tool_name == "rollback_service":
            if name not in self.world["services"]:
                result = f"ERROR: Unknown service '{name}'"
            elif name == bug_svc:
                result = (
                    f"Rollback attempted for '{name}'.\n"
                    "  The binary version changed, but the active bad config is still present.\n"
                    "  The incident has not improved."
                )
                self.penalties += 0.05
            else:
                result = f"Service '{name}' rolled back. No relevant deployment was found for this outage."
                self.penalties += 0.05

        elif tool_name == "run_diagnostic":
            check = args.get("check", "")
            if check not in DIAGNOSTIC_CHECKS:
                result = (
                    f"ERROR: Unknown diagnostic '{check}'. "
                    f"Available: {', '.join(DIAGNOSTIC_CHECKS.keys())}"
                )
            elif name == "auth-service" and check == "ssl":
                result = (
                    "=== DIAGNOSTIC: ssl - auth-service ===\n"
                    "  Certificate: VALID\n"
                    "  Expiry: 30 days remaining\n"
                    "  Chain: complete\n"
                    "  Result: warning is informational and not customer-impacting right now."
                )
                self._services_investigated.add(name)
                self._check_investigation_milestone()
            elif name == "message-queue" and check == "cpu":
                result = (
                    "=== DIAGNOSTIC: cpu - message-queue ===\n"
                    "  CPU usage: 82% (elevated)\n"
                    "  Top process: daily-report-generation\n"
                    "  Analysis: this spike matches the scheduled batch window and is expected noise."
                )
                self._services_investigated.add(name)
                self._check_investigation_milestone()
            elif name == bug_svc and check == "connectivity":
                result = self._connectivity_diagnostic_output()
                self.milestones["checked_bug_config"] = True
                self._services_investigated.add(name)
                self._check_investigation_milestone()
                self._maybe_unlock_root_cause()
            elif name in self.world["services"]:
                result = (
                    f"=== DIAGNOSTIC: {check} - {name} ===\n"
                    "  Result: checks passed\n"
                    "  No primary fault detected."
                )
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
                        f"  HTTP GET /{name}/health -> 200 OK\n"
                        "  Status: HEALTHY"
                    )
                    if self.milestones["fixed_bug_config"] and name in self._backend_services:
                        self._services_verified_after_fix.add(name)
                        verified = len(self._services_verified_after_fix)
                        if verified >= 2:
                            self.milestones["verified_2_services"] = True
                        if verified >= 4:
                            self.milestones["verified_all_services"] = True
                else:
                    result = (
                        f"=== TEST: {name} ===\n"
                        f"  HTTP GET /{name}/health -> 503 Service Unavailable\n"
                        f"  Status: {status.upper()}\n"
                        "  Note: The service still reflects the unresolved upstream incident."
                    )

        else:
            result = self._handle_context_tool(tool_name, args)
            if result is None:
                result = f"ERROR: Unknown command '{tool_name}'"

        return result, reward

    def _fix_success_message(self) -> str:
        """Generate a success message appropriate to the seed's bug type."""
        if self.seed == 0:
            return (
                f"Config updated: {self._bug_service}.{self._bug_key} = {self._bug_fix_value}\n"
                "  Correct health-check port restored.\n"
                "  All four backends are rejoining rotation."
            )
        if self.seed == 1:
            return (
                f"Config updated: {self._bug_service}.{self._bug_key} = {self._bug_fix_value}\n"
                "  Backend timeout restored to a sane value.\n"
                "  Health checks are succeeding again across all backends."
            )
        return (
            f"Config updated: {self._bug_service}.{self._bug_key} = {self._bug_fix_value}\n"
            "  User route target restored to the expected upstream.\n"
            "  Cascading user-facing errors are recovering."
        )

    def _connectivity_diagnostic_output(self) -> str:
        """Generate connectivity diagnostic output appropriate to the seed's bug."""
        if self.seed == 0:
            return (
                f"=== DIAGNOSTIC: connectivity - {self._bug_service} ===\n"
                "  Listener port 80: OPEN\n"
                f"  Health checks use port {self._bug_wrong_value}\n"
                f"  api-gateway:{self._bug_wrong_value} -> CONNECTION REFUSED\n"
                f"  auth-service:{self._bug_wrong_value} -> CONNECTION REFUSED\n"
                f"  user-service:{self._bug_wrong_value} -> CONNECTION REFUSED\n"
                f"  payment-service:{self._bug_wrong_value} -> CONNECTION REFUSED\n"
                "  Direct probes on 8080 succeed, so the configured health-check port is likely wrong."
            )
        if self.seed == 1:
            return (
                f"=== DIAGNOSTIC: connectivity - {self._bug_service} ===\n"
                "  Listener port 80: OPEN\n"
                f"  Backend timeout configured to {self._bug_wrong_value}ms\n"
                f"  api-gateway -> TIMEOUT after {self._bug_wrong_value}ms\n"
                f"  auth-service -> TIMEOUT after {self._bug_wrong_value}ms\n"
                f"  user-service -> TIMEOUT after {self._bug_wrong_value}ms\n"
                f"  payment-service -> TIMEOUT after {self._bug_wrong_value}ms\n"
                "  All backends respond when probed directly, so the timeout is unrealistically short."
            )
        return (
            f"=== DIAGNOSTIC: connectivity - {self._bug_service} ===\n"
            f"  Upstream host configured as '{self._bug_wrong_value}'\n"
            f"  DNS lookup for '{self._bug_wrong_value}' failed\n"
            "  Other routes still resolve, which points to a single bad route target."
        )

    def _check_investigation_milestone(self) -> None:
        """Award milestone for investigating at least 3 distinct services."""
        if len(self._services_investigated) >= 3:
            self.milestones["investigated_3_services"] = True
            self._maybe_unlock_root_cause()

    def _recover_all_services(self) -> None:
        """All affected backend services recover after the config bug is fixed."""
        for svc_name in self._backend_services:
            self.world["services"][svc_name]["status"] = "healthy"
            self.world["services"][svc_name]["metrics"] = dict(HEALTHY_DEFAULTS[svc_name])
        self.world["alerts"] = []

    def _evolve_world(self, step_count: int) -> None:
        """Without a fix, the incident keeps getting noisier and more expensive."""
        if self.milestones["fixed_bug_config"]:
            return

        if step_count % 5 == 0:
            for svc_name in self._backend_services:
                svc = self.world["services"].get(svc_name, {})
                if svc.get("status") == "degraded":
                    current_err = svc.get("metrics", {}).get("error_rate", 25.0)
                    svc["metrics"]["error_rate"] = min(95.0, current_err + 8.0)
                    svc["metrics"]["latency_p99"] = min(
                        30000,
                        svc["metrics"].get("latency_p99", 2000) + 500,
                    )

    def _raw_grade(self) -> float:
        """Unclamped grade for delta-reward computation."""
        score = 0.0
        if self.milestones["viewed_alerts"]:
            score += 0.05
        if self.milestones["checked_dashboard"]:
            score += 0.05
        if self.milestones["investigated_3_services"]:
            score += 0.05
        if self.milestones["reviewed_change_evidence"]:
            score += 0.10
        if self.milestones["checked_bug_config"]:
            score += 0.05
        if self.milestones["identified_root_cause"]:
            score += 0.15
        if self.milestones["fixed_bug_config"]:
            score += 0.25
        if self.milestones["verified_2_services"]:
            score += 0.10
        if self.milestones["verified_all_services"]:
            score += 0.10
        if self.milestones["documented_resolution"]:
            score += 0.05
        if self.milestones["fixed_bug_config"] and self._step_count <= 22:
            score += 0.05
        if self._unnecessary_restarts == 0 and self._step_count > 0:
            score += 0.03
        if self._red_herring_fixes == 0 and self.milestones["fixed_bug_config"]:
            score += 0.02
        score -= self.penalties
        return score

    def grade(self) -> float:
        return max(0.0, min(1.0, self._raw_grade()))

    def is_done(self) -> bool:
        """Task ends only after all impacted backends are verified or time runs out."""
        return self.milestones["verified_all_services"] or self._step_count >= self.max_steps
