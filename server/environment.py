"""
Production Incident Triage Environment — MCPEnvironment Implementation.

Exposes 10 diagnostic MCP tools for investigating and resolving
production incidents across a simulated 8-service microservice architecture.

Observation metadata contract (consistent across all tasks, all steps):
    result          str   — Tool output text shown to agent
    task            str   — "easy" | "medium" | "hard"
    step            int   — Current step number
    score           float — Current normalized grade [0.0, 1.0]
    score_breakdown dict  — {milestone_name: bool}
    incident_status str   — "resolved" | "degraded" | "critical" | "unknown"
    incident_state  dict  — Service snapshots, active alerts, steps_remaining
    steps_remaining int   — max_steps - current_step
"""

from typing import Any, Optional
from uuid import uuid4

try:
    from openenv.core.env_server.mcp_environment import MCPEnvironment
    from openenv.core.env_server.types import Action, Observation, State
except ImportError:
    from openenv.core.env_server.mcp_environment import MCPEnvironment
    from openenv.core.env_server.types import Action, Observation, State

from fastmcp import FastMCP

from tasks import TASK_REGISTRY


class IncidentTriageEnvironment(MCPEnvironment):
    """
    Simulates production incident triage and resolution.

    The agent receives alerts about failing services and must use diagnostic
    tools (logs, metrics, config inspection) to identify root causes and
    apply fixes. Three difficulty levels test progressively harder scenarios.
    Each difficulty level supports 3 seeded variants (seed=0,1,2) to prevent
    agents memorising solutions instead of reasoning.

    Tools:
        view_alerts, check_service, check_logs, check_metrics,
        check_config, update_config, restart_service, rollback_service,
        run_diagnostic, test_service
    """

    def __init__(self):
        mcp = FastMCP("incident_triage")

        # ── MCP Tool Definitions ─────────────────────────────────────

        @mcp.tool
        def view_alerts() -> str:
            """View all active PagerDuty-style alerts with severity and status."""
            return self._handle_tool("view_alerts", {})

        @mcp.tool
        def check_service(name: str) -> str:
            """Check the current status, health, and key metrics of a service.

            Args:
                name: Service name (e.g. 'user-service', 'database', 'load-balancer')
            """
            return self._handle_tool("check_service", {"name": name})

        @mcp.tool
        def check_logs(name: str) -> str:
            """View recent timestamped log entries for a service.

            Args:
                name: Service name to view logs for
            """
            return self._handle_tool("check_logs", {"name": name})

        @mcp.tool
        def check_metrics(name: str) -> str:
            """View detailed performance metrics: CPU, memory, latency, error rate, connections.

            Args:
                name: Service name to check metrics for
            """
            return self._handle_tool("check_metrics", {"name": name})

        @mcp.tool
        def check_config(name: str) -> str:
            """View the current configuration key-value pairs of a service.

            Args:
                name: Service name to inspect configuration for
            """
            return self._handle_tool("check_config", {"name": name})

        @mcp.tool
        def update_config(name: str, key: str, value: str) -> str:
            """Update a configuration value for a service. Takes effect immediately.

            Args:
                name: Service name to update config for
                key: Configuration key to change
                value: New value to set
            """
            return self._handle_tool("update_config", {"name": name, "key": key, "value": value})

        @mcp.tool
        def restart_service(name: str) -> str:
            """Restart a service. Clears in-memory state and reconnects.

            Args:
                name: Service name to restart
            """
            return self._handle_tool("restart_service", {"name": name})

        @mcp.tool
        def rollback_service(name: str) -> str:
            """Rollback a service to its previous deployment version.

            Args:
                name: Service name to rollback
            """
            return self._handle_tool("rollback_service", {"name": name})

        @mcp.tool
        def run_diagnostic(name: str, check: str) -> str:
            """Run a specific diagnostic check on a service.

            Args:
                name: Service name to diagnose
                check: Type of check — one of: connectivity, disk, memory, cpu, dns, ssl
            """
            return self._handle_tool("run_diagnostic", {"name": name, "check": check})

        @mcp.tool
        def test_service(name: str) -> str:
            """Test if a service is responding correctly by sending a health check request.

            Args:
                name: Service name to test
            """
            return self._handle_tool("test_service", {"name": name})

        # ── Initialize ───────────────────────────────────────────────

        super().__init__(mcp)
        self._state = State(episode_id=str(uuid4()), step_count=0)
        self._active_task = None
        self._step_result = ""
        self._step_reward = 0.0
        self._step_done = False
        self._total_reward = 0.0
        self._task_name = "none"
        self._seed = 0

    # ── Tool handler ─────────────────────────────────────────────────

    def _handle_tool(self, tool_name: str, args: dict) -> str:
        """Central handler: delegates to the active task's process_action."""
        if not self._active_task:
            return "ERROR: No active task. Call reset(task_name='easy|medium|hard') first."

        result, reward, done = self._active_task.process_action(tool_name, args)
        self._step_result = result
        self._step_reward = reward
        self._step_done = done
        self._total_reward = round(self._total_reward + reward, 4)
        return result

    # ── Observation builder ─────────────────────────────────────────

    def _build_observation(self, base_obs: Observation, result_text: str = "") -> Observation:
        """Build a rich, consistently structured observation."""
        grade = round(self._active_task.grade(), 4) if self._active_task else 0.0
        incident_state = self._active_task.get_incident_state() if self._active_task else {}

        metadata = dict(base_obs.metadata) if base_obs.metadata else {}
        metadata.update({
            # Required evaluator fields
            "result":           result_text or metadata.get("result", ""),
            "task":             self._task_name,
            "step":             self._state.step_count,
            "score":            grade,
            "score_breakdown":  dict(self._active_task.milestones) if self._active_task else {},
            "incident_status":  incident_state.get("incident_status", "unknown"),
            # Rich context for agents and judges
            "incident_state":   incident_state,
            "steps_remaining":  max(0, (self._active_task.max_steps if self._active_task else 0) - self._state.step_count),
            "total_reward":     round(self._total_reward, 4),
            "grade":            grade,
        })

        return Observation(
            done=self._step_done,
            reward=round(self._step_reward, 4),
            metadata=metadata,
        )

    # ── OpenEnv API ──────────────────────────────────────────────────

    def reset(
        self,
        seed: Optional[int] = None,
        episode_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Observation:
        """
        Reset the environment with a new task.

        Args:
            seed: Optional random seed. If not provided, falls back to
                  kwargs['seed'] then defaults to 0. Seed selects one of
                  3 scenario variants per task for generalization testing.
            episode_id: Optional episode ID
            **kwargs: Must include task_name ('easy', 'medium', or 'hard')
                      May include seed=<int> for scenario variant selection
        """
        self._task_name = kwargs.get("task_name", "easy")

        # Resolve seed: explicit arg > kwargs > default 0
        resolved_seed = seed if seed is not None else kwargs.get("seed", 0)
        self._seed = int(resolved_seed)

        task_cls = TASK_REGISTRY.get(self._task_name)
        if not task_cls:
            return Observation(
                done=True,
                reward=0.0,
                metadata={
                    "result": f"Unknown task '{self._task_name}'. Valid: {list(TASK_REGISTRY.keys())}",
                    "error": f"Unknown task '{self._task_name}'",
                    "task": self._task_name,
                    "step": 0,
                    "score": 0.0,
                    "score_breakdown": {},
                    "incident_status": "unknown",
                    "incident_state": {},
                    "steps_remaining": 0,
                    "total_reward": 0.0,
                    "grade": 0.0,
                },
            )

        # Create task with seed for scenario variant
        self._active_task = task_cls(seed=self._seed)
        description = self._active_task.setup()

        # Reset state
        self._state = State(
            episode_id=episode_id or str(uuid4()),
            step_count=0,
        )
        self._total_reward = 0.0
        self._step_reward = 0.0
        self._step_done = False
        self._step_result = ""

        incident_state = self._active_task.get_incident_state()

        return Observation(
            done=False,
            reward=0.0,
            metadata={
                "result":           description,
                "scenario":         description,  # kept for backwards compat
                "task":             self._task_name,
                "seed":             self._seed,
                "step":             0,
                "score":            0.0,
                "score_breakdown":  dict(self._active_task.milestones),
                "incident_status":  incident_state.get("incident_status", "unknown"),
                "incident_state":   incident_state,
                "steps_remaining":  self._active_task.max_steps,
                "total_reward":     0.0,
                "grade":            0.0,
                "message":          f"Incident triage environment ready. Task: {self._task_name} (seed={self._seed})",
                "max_steps":        self._active_task.max_steps,
            },
        )

    def _step_impl(
        self,
        action: Action,
        timeout_s: Optional[float] = None,
        **kwargs: Any,
    ) -> Observation:
        """Handle non-MCP actions (returns an error message)."""
        return Observation(
            done=False,
            reward=0.0,
            metadata={
                "result": (
                    f"Unknown action type: {type(action).__name__}. "
                    "Use ListToolsAction or CallToolAction for MCP interactions."
                ),
                "error": f"Unknown action type: {type(action).__name__}",
                "task": self._task_name,
                "step": self._state.step_count,
                "score": 0.0,
                "score_breakdown": {},
                "incident_status": "unknown",
                "incident_state": {},
                "steps_remaining": 0,
                "total_reward": round(self._total_reward, 4),
                "grade": 0.0,
            },
        )

    def step(
        self,
        action: Action,
        timeout_s: Optional[float] = None,
        **kwargs: Any,
    ) -> Observation:
        """Execute a step. Increments step count, processes the MCP tool call."""
        self._state.step_count += 1
        self._step_reward = 0.0
        self._step_done = False
        self._step_result = ""

        # Let MCPEnvironment handle the tool routing
        obs = super().step(action, timeout_s=timeout_s, **kwargs)

        # Check step limit
        if self._active_task and self._state.step_count >= self._active_task.max_steps:
            self._step_done = True

        return self._build_observation(obs, self._step_result)

    async def step_async(
        self,
        action: Action,
        timeout_s: Optional[float] = None,
        **kwargs: Any,
    ) -> Observation:
        """Async step for WebSocket handler."""
        self._state.step_count += 1
        self._step_reward = 0.0
        self._step_done = False
        self._step_result = ""

        obs = await super().step_async(action, timeout_s=timeout_s, **kwargs)

        if self._active_task and self._state.step_count >= self._active_task.max_steps:
            self._step_done = True

        return self._build_observation(obs, self._step_result)

    @property
    def state(self) -> State:
        """Current environment state with structured incident snapshot."""
        return self._state
