"""
Base task class for incident triage scenarios.

Each task defines a scenario, processes agent actions, tracks milestones,
and computes a deterministic grade between 0.0 and 1.0.

Reward design: step_reward = Δgrade = grade_after - grade_before.
This means:
  - Penalty steps immediately show negative step rewards
  - Cumulative step rewards equal the final grade
  - The RL training signal is information-theoretically correct
"""

from abc import ABC, abstractmethod
import copy


class BaseTask(ABC):
    """Abstract base for incident triage tasks."""

    max_steps: int = 15  # Override in subclasses

    def __init__(self, seed: int = 0):
        self.seed = seed
        self.world = {}            # Mutable world state
        self.milestones = {}       # Milestone tracking {name: bool}
        self.actions_history = []  # List of (tool_name, args_tuple)
        self.penalties = 0.0       # Accumulated penalties
        self._step_count = 0       # Steps taken so far

    @abstractmethod
    def setup(self) -> str:
        """Initialize the scenario world state. Returns initial description text."""
        pass

    @abstractmethod
    def _process(self, tool_name: str, args: dict) -> tuple:
        """
        Process an action against the world state.
        Returns (result_text: str, _unused_reward: float).
        NOTE: The reward value returned here is IGNORED.
              All rewards come from grade() delta in process_action().
        """
        pass

    @abstractmethod
    def grade(self) -> float:
        """Compute deterministic final grade in [0.0, 1.0] (clamped)."""
        pass

    def _raw_grade(self) -> float:
        """
        Unclamped grade for Δ-reward computation.
        Subclasses that override grade() with max(0, min(1, ...)) should also
        let _raw_grade() return the value *before* the outer clamp.
        Default: same as grade() — subclasses override if they clamp.
        """
        return self.grade()

    def is_done(self) -> bool:
        """Check if the episode should end."""
        return self._step_count >= self.max_steps

    def get_incident_state(self) -> dict:
        """Return a structured snapshot of the current incident state for observations."""
        services_snapshot = {}
        for name, svc in self.world.get("services", {}).items():
            m = svc.get("metrics", {})
            services_snapshot[name] = {
                "status": svc.get("status", "unknown"),
                "cpu": m.get("cpu", 0),
                "memory": m.get("memory", 0),
                "latency_p99": m.get("latency_p99", 0),
                "error_rate": m.get("error_rate", 0.0),
                "connections": m.get("connections", 0),
            }

        active_alerts = len(self.world.get("alerts", []))
        steps_remaining = max(0, self.max_steps - self._step_count)

        return {
            "services": services_snapshot,
            "alerts": copy.deepcopy(self.world.get("alerts", [])),
            "active_alerts": active_alerts,
            "steps_remaining": steps_remaining,
            "score_so_far": round(self.grade(), 3),
            "score_breakdown": dict(self.milestones),
            "incident_status": self._incident_status(),
            "ticket": copy.deepcopy(self.world.get("ticket")),
        }

    def _incident_status(self) -> str:
        """Determine overall incident status from world state."""
        services = self.world.get("services", {})
        statuses = [s.get("status", "unknown") for s in services.values()]
        if all(s == "healthy" for s in statuses):
            return "resolved"
        if any(s == "down" for s in statuses):
            return "critical"
        if any(s == "degraded" for s in statuses):
            return "degraded"
        return "unknown"

    def _evolve_world(self, step_count: int) -> None:
        """
        Evolve world state over time to simulate degradation under inaction.
        Subclasses override this to implement task-specific evolution.
        Called after every step in process_action().
        """
        pass

    def process_action(self, tool_name: str, args: dict) -> tuple:
        """
        Central action processor.

        Implements Δgrade reward: step_reward = grade_after - grade_before.
        This guarantees:
          - Penalty actions produce *immediate* negative step rewards
          - Sum of all step rewards equals the final grade
          - The RL training signal is fully consistent

        Returns (result_text, step_reward, done).
        """
        action_key = (tool_name, tuple(sorted(args.items())))

        # Detect repeated consecutive action
        repeated = (
            len(self.actions_history) > 0
            and self.actions_history[-1] == action_key
        )

        # Apply repeat penalty and increment step count BEFORE grade_before,
        # so grade_before and grade_after are evaluated at the same step_count.
        # This prevents step_count-dependent grade terms from causing spurious deltas.
        if repeated:
            self.penalties += 0.02

        self.actions_history.append(action_key)
        self._step_count += 1

        # Snapshot grade BEFORE action (at current step_count, with repeat penalty applied)
        # Use raw (unclamped) grade so penalty-only steps can produce negative Δ
        grade_before = self._raw_grade()

        # Delegate to subclass (returned reward is ignored — we use Δgrade)
        result, _ = self._process(tool_name, args)

        # Evolve world state after each action
        self._evolve_world(self._step_count)

        # Snapshot grade AFTER action (including any penalties applied inside _process)
        grade_after = self._raw_grade()

        # Step reward = exact change in raw grade (can be negative for bad actions)
        # Note: we DON'T clamp step_reward so the agent sees genuine negative signals
        step_reward = round(grade_after - grade_before, 4)

        return result, step_reward, self.is_done()

    # ── Shared formatters ──────────────────────────────────────────

    def _format_alerts(self) -> str:
        """Format alerts for display."""
        alerts = self.world.get("alerts", [])
        if not alerts:
            return "No active alerts."
        lines = ["=== ACTIVE ALERTS ==="]
        for a in alerts:
            lines.append(
                f"  [{a['severity']}] {a['id']} | {a['service']}\n"
                f"           {a['message']}\n"
                f"           Triggered: {a['triggered_at']} | Status: {a['status']}"
            )
        lines.append(f"\nTotal: {len(alerts)} active alert(s)")
        return "\n".join(lines)

    def _format_service(self, name: str) -> str:
        """Format service status summary."""
        svc = self.world["services"].get(name)
        if not svc:
            return f"ERROR: Unknown service '{name}'. Valid services: {', '.join(self.world['services'].keys())}"
        m = svc["metrics"]
        return (
            f"=== SERVICE: {name} ===\n"
            f"  Status:     {svc['status'].upper()}\n"
            f"  CPU:        {m['cpu']}%\n"
            f"  Memory:     {m['memory']}%\n"
            f"  Latency:    {m['latency_p99']}ms (p99)\n"
            f"  Error Rate: {m['error_rate']}%\n"
            f"  Connections: {m['connections']}"
        )

    def _format_logs(self, name: str) -> str:
        """Format log entries for a service."""
        if name not in self.world["services"]:
            return f"ERROR: Unknown service '{name}'. Valid services: {', '.join(self.world['services'].keys())}"
        logs = self.world.get("logs", {}).get(name, [])
        if not logs:
            return f"=== LOGS: {name} ===\n  (no recent entries)"
        lines = [f"=== LOGS: {name} (last {len(logs)} entries) ==="]
        for entry in logs:
            lines.append(f"  {entry}")
        return "\n".join(lines)

    def _format_metrics(self, name: str) -> str:
        """Format detailed metrics."""
        svc = self.world["services"].get(name)
        if not svc:
            return f"ERROR: Unknown service '{name}'. Valid services: {', '.join(self.world['services'].keys())}"
        m = svc["metrics"]
        return (
            f"=== METRICS: {name} ===\n"
            f"  CPU Usage:       {m['cpu']}%\n"
            f"  Memory Usage:    {m['memory']}%\n"
            f"  Latency (p99):   {m['latency_p99']}ms\n"
            f"  Error Rate:      {m['error_rate']}%\n"
            f"  Active Conns:    {m['connections']}"
        )

    def _format_config(self, name: str) -> str:
        """Format service configuration."""
        svc = self.world["services"].get(name)
        if not svc:
            return f"ERROR: Unknown service '{name}'. Valid services: {', '.join(self.world['services'].keys())}"
        config = svc.get("config", {})
        lines = [f"=== CONFIG: {name} ==="]
        for k, v in config.items():
            lines.append(f"  {k}: {v}")
        return "\n".join(lines)

    def _handle_context_tool(self, tool_name: str, args: dict) -> str | None:
        """Handle non-invasive incident workflow tools shared across tasks."""
        if tool_name == "view_dashboard":
            return self._format_dashboard(args.get("name"))
        if tool_name == "view_deploy_history":
            return self._format_deploy_history(args.get("name", ""))
        if tool_name == "lookup_runbook":
            return self._format_runbook(args.get("name", ""))
        if tool_name == "view_recent_incidents":
            return self._format_recent_incidents(args.get("name", ""))
        if tool_name == "check_ownership":
            return self._format_ownership(args.get("name", ""))
        if tool_name == "update_ticket":
            return self._update_ticket(
                status=args.get("status", ""),
                note=args.get("note", ""),
            )
        return None

    def _format_dashboard(self, name: str | None = None) -> str:
        """Format a noisy dashboard summary or service-specific panel."""
        dashboard = self.world.get("dashboard", {})
        if not dashboard:
            return "No dashboard data available."

        if name:
            panels = dashboard.get("services", {}).get(name)
            if not panels:
                return (
                    f"ERROR: Unknown dashboard view '{name}'. "
                    f"Valid services: {', '.join(sorted(dashboard.get('services', {}).keys()))}"
                )
            lines = [f"=== DASHBOARD: {name} ==="]
            lines.extend(f"  - {panel}" for panel in panels)
            return "\n".join(lines)

        summary = dashboard.get("summary", [])
        lines = ["=== DASHBOARD: overview ==="]
        lines.extend(f"  - {panel}" for panel in summary)
        return "\n".join(lines)

    def _format_deploy_history(self, name: str) -> str:
        """Format recent deploy/change history for a service."""
        deploys = self.world.get("deploy_history", {})
        history = deploys.get(name)
        if not history:
            return f"No deploy history found for '{name}'."

        lines = [f"=== DEPLOY HISTORY: {name} ==="]
        for entry in history:
            lines.append(
                f"  [{entry['timestamp']}] {entry['change_id']} | actor={entry['actor']} | "
                f"version={entry['version']} | status={entry['status']}"
            )
            lines.append(f"       {entry['summary']}")
        return "\n".join(lines)

    def _format_runbook(self, name: str) -> str:
        """Format a runbook lookup."""
        runbook = self.world.get("runbooks", {}).get(name)
        if not runbook:
            known = ", ".join(sorted(self.world.get("runbooks", {}).keys()))
            return f"ERROR: No runbook found for '{name}'. Known runbooks: {known}"

        lines = [
            f"=== RUNBOOK: {name} ===",
            f"  Title: {runbook['title']}",
            f"  Use when: {runbook['use_when']}",
            "  Steps:",
        ]
        lines.extend(f"    {idx}. {step}" for idx, step in enumerate(runbook["steps"], start=1))
        lines.append(f"  Escalation: {runbook['escalation']}")
        return "\n".join(lines)

    def _format_recent_incidents(self, name: str) -> str:
        """Format recent incidents for a service or incident domain."""
        incidents = self.world.get("recent_incidents", {}).get(name)
        if not incidents:
            return f"No recent incidents recorded for '{name}'."

        lines = [f"=== RECENT INCIDENTS: {name} ==="]
        for incident in incidents:
            lines.append(
                f"  {incident['id']} | {incident['started_at']} | {incident['severity']} | {incident['summary']}"
            )
            lines.append(f"       Resolution: {incident['resolution']}")
        return "\n".join(lines)

    def _format_ownership(self, name: str) -> str:
        """Format ownership and escalation details."""
        owner = self.world.get("service_owners", {}).get(name)
        if not owner:
            return f"No ownership metadata found for '{name}'."

        lines = [
            f"=== OWNERSHIP: {name} ===",
            f"  Team: {owner['team']}",
            f"  Primary on-call: {owner['primary']}",
            f"  Secondary: {owner['secondary']}",
            f"  Escalation: {owner['escalation']}",
        ]
        if owner.get("hint"):
            lines.append(f"  Hint: {owner['hint']}")
        return "\n".join(lines)

    def _update_ticket(self, status: str, note: str) -> str:
        """Update the active incident ticket."""
        ticket = self.world.get("ticket")
        if not ticket:
            return "ERROR: No active incident ticket is linked to this scenario."

        update = {
            "at": f"step-{self._step_count:02d}",
            "author": "incident-agent",
            "status": status,
            "note": note,
        }
        ticket["status"] = status
        ticket.setdefault("updates", []).append(update)

        return (
            "=== TICKET UPDATED ===\n"
            f"  Ticket: {ticket['id']}\n"
            f"  Status: {status}\n"
            f"  Note: {note}"
        )
