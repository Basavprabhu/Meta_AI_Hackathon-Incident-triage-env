"""
Base task class for incident triage scenarios.

Each task defines a scenario, processes agent actions, tracks milestones,
and computes a deterministic grade between 0.0 and 1.0.
"""

from abc import ABC, abstractmethod


class BaseTask(ABC):
    """Abstract base for incident triage tasks."""

    max_steps: int = 15  # Override in subclasses

    def __init__(self):
        self.world = {}            # Mutable world state
        self.milestones = {}       # Milestone tracking {name: bool}
        self.actions_history = []  # List of (tool_name, args_tuple)
        self.penalties = 0.0       # Accumulated penalties

    @abstractmethod
    def setup(self) -> str:
        """Initialize the scenario world state. Returns initial description text."""
        pass

    @abstractmethod
    def _process(self, tool_name: str, args: dict) -> tuple:
        """
        Process an action against the world state.
        Returns (result_text: str, milestone_reward: float).
        """
        pass

    @abstractmethod
    def grade(self) -> float:
        """Compute deterministic final grade in [0.0, 1.0]."""
        pass

    def is_done(self) -> bool:
        """Check if the episode should end."""
        return len(self.actions_history) >= self.max_steps

    def process_action(self, tool_name: str, args: dict) -> tuple:
        """
        Central action processor. Handles repeat detection and penalty tracking.
        Returns (result_text, step_reward, done).
        """
        action_key = (tool_name, tuple(sorted(args.items())))

        # Detect repeated consecutive action
        repeated = (
            len(self.actions_history) > 0
            and self.actions_history[-1] == action_key
        )
        if repeated:
            self.penalties += 0.02

        self.actions_history.append(action_key)

        # Delegate to subclass
        result, milestone_reward = self._process(tool_name, args)

        # Step reward = milestone reward minus any repeat penalty
        step_reward = milestone_reward - (0.02 if repeated else 0.0)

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
