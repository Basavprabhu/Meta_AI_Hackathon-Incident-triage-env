"""
Production Incident Triage Environment — MCPEnvironment Implementation.

Exposes 10 diagnostic MCP tools for investigating and resolving
production incidents across a simulated 8-service microservice architecture.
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
        self._step_reward = 0.0
        self._step_done = False
        self._total_reward = 0.0
        self._task_name = "none"

    # ── Tool handler ─────────────────────────────────────────────────

    def _handle_tool(self, tool_name: str, args: dict) -> str:
        """Central handler: delegates to the active task's process_action."""
        if not self._active_task:
            return "ERROR: No active task. Call reset(task_name='easy|medium|hard') first."

        result, reward, done = self._active_task.process_action(tool_name, args)
        self._step_reward = reward
        self._step_done = done
        self._total_reward += reward
        return result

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
            seed: Optional random seed (unused — scenarios are deterministic)
            episode_id: Optional episode ID
            **kwargs: Must include task_name ('easy', 'medium', or 'hard')
        """
        self._task_name = kwargs.get("task_name", "easy")

        # Create the task
        task_cls = TASK_REGISTRY.get(self._task_name)
        if not task_cls:
            return Observation(
                done=True,
                reward=0.0,
                metadata={
                    "error": f"Unknown task '{self._task_name}'. Valid: {list(TASK_REGISTRY.keys())}"
                },
            )

        self._active_task = task_cls()
        description = self._active_task.setup()

        # Reset state
        self._state = State(
            episode_id=episode_id or str(uuid4()),
            step_count=0,
        )
        self._total_reward = 0.0
        self._step_reward = 0.0
        self._step_done = False

        return Observation(
            done=False,
            reward=0.0,
            metadata={
                "scenario": description,
                "task": self._task_name,
                "max_steps": self._active_task.max_steps,
                "message": f"Incident triage environment ready. Task: {self._task_name}",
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
                "error": (
                    f"Unknown action type: {type(action).__name__}. "
                    "Use ListToolsAction or CallToolAction for MCP interactions."
                )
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

        # Let MCPEnvironment handle the tool routing
        obs = super().step(action, timeout_s=timeout_s, **kwargs)

        # Check step limit
        if self._active_task and self._state.step_count >= self._active_task.max_steps:
            self._step_done = True

        # Build enhanced observation with our reward/done/metadata
        metadata = dict(obs.metadata) if obs.metadata else {}
        metadata.update({
            "step": self._state.step_count,
            "total_reward": round(self._total_reward, 2),
            "grade": round(self._active_task.grade(), 2) if self._active_task else 0.0,
            "task": self._task_name,
        })

        return Observation(
            done=self._step_done,
            reward=round(self._step_reward, 2),
            metadata=metadata,
        )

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

        obs = await super().step_async(action, timeout_s=timeout_s, **kwargs)

        if self._active_task and self._state.step_count >= self._active_task.max_steps:
            self._step_done = True

        metadata = dict(obs.metadata) if obs.metadata else {}
        metadata.update({
            "step": self._state.step_count,
            "total_reward": round(self._total_reward, 2),
            "grade": round(self._active_task.grade(), 2) if self._active_task else 0.0,
            "task": self._task_name,
        })

        return Observation(
            done=self._step_done,
            reward=round(self._step_reward, 2),
            metadata=metadata,
        )

    @property
    def state(self) -> State:
        """Current environment state."""
        return self._state
