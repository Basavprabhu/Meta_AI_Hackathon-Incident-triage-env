"""OpenEnv MCP environment for the incident triage benchmark."""

from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from fastmcp import FastMCP

try:
    from openenv.core.env_server.mcp_environment import MCPEnvironment
    from openenv.core.env_server.types import Action, Observation
except ImportError:
    from openenv.core.env_server.mcp_environment import MCPEnvironment
    from openenv.core.env_server.types import Action, Observation

from tasks import TASK_REGISTRY
from server.models import IncidentObservation, IncidentObservationMetadata, IncidentState


class IncidentTriageEnvironment(MCPEnvironment):
    """Simulates production incident triage and resolution."""

    def __init__(self):
        mcp = FastMCP("incident_triage")

        @mcp.tool
        def view_alerts() -> str:
            return self._handle_tool("view_alerts", {})

        @mcp.tool
        def check_service(name: str) -> str:
            return self._handle_tool("check_service", {"name": name})

        @mcp.tool
        def check_logs(name: str) -> str:
            return self._handle_tool("check_logs", {"name": name})

        @mcp.tool
        def check_metrics(name: str) -> str:
            return self._handle_tool("check_metrics", {"name": name})

        @mcp.tool
        def check_config(name: str) -> str:
            return self._handle_tool("check_config", {"name": name})

        @mcp.tool
        def update_config(name: str, key: str, value: str) -> str:
            return self._handle_tool("update_config", {"name": name, "key": key, "value": value})

        @mcp.tool
        def restart_service(name: str) -> str:
            return self._handle_tool("restart_service", {"name": name})

        @mcp.tool
        def rollback_service(name: str) -> str:
            return self._handle_tool("rollback_service", {"name": name})

        @mcp.tool
        def run_diagnostic(name: str, check: str) -> str:
            return self._handle_tool("run_diagnostic", {"name": name, "check": check})

        @mcp.tool
        def test_service(name: str) -> str:
            return self._handle_tool("test_service", {"name": name})

        @mcp.tool
        def view_dashboard(name: Optional[str] = None) -> str:
            args = {"name": name} if name else {}
            return self._handle_tool("view_dashboard", args)

        @mcp.tool
        def view_deploy_history(name: str) -> str:
            return self._handle_tool("view_deploy_history", {"name": name})

        @mcp.tool
        def lookup_runbook(name: str) -> str:
            return self._handle_tool("lookup_runbook", {"name": name})

        @mcp.tool
        def view_recent_incidents(name: str) -> str:
            return self._handle_tool("view_recent_incidents", {"name": name})

        @mcp.tool
        def check_ownership(name: str) -> str:
            return self._handle_tool("check_ownership", {"name": name})

        @mcp.tool
        def update_ticket(status: str, note: str) -> str:
            return self._handle_tool("update_ticket", {"status": status, "note": note})

        super().__init__(mcp)
        self._state = IncidentState(episode_id=str(uuid4()), step_count=0)
        self._active_task = None
        self._step_result = ""
        self._step_reward = 0.0
        self._step_done = False
        self._total_reward = 0.0
        self._task_name = "none"
        self._seed = 0

    def _handle_tool(self, tool_name: str, args: dict) -> str:
        if not self._active_task:
            return "ERROR: No active task. Call reset(task_name='easy|medium|hard') first."

        result, reward, done = self._active_task.process_action(tool_name, args)
        self._step_result = result
        self._step_reward = reward
        self._step_done = done
        self._total_reward = round(self._total_reward + reward, 4)
        return result

    def _update_state_snapshot(self) -> None:
        incident_state = self._active_task.get_incident_state() if self._active_task else {}
        self._state = IncidentState(
            episode_id=self._state.episode_id,
            step_count=self._state.step_count,
            task_name=self._task_name,
            seed=self._seed,
            max_steps=self._active_task.max_steps if self._active_task else 0,
            incident_status=incident_state.get("incident_status", "unknown"),
            services=incident_state.get("services", {}),
            active_alerts=incident_state.get("active_alerts", 0),
            alerts=incident_state.get("alerts", []),
            score_breakdown=incident_state.get("score_breakdown", {}),
            steps_remaining=incident_state.get("steps_remaining", 0),
            total_reward=round(self._total_reward, 4),
            ticket=incident_state.get("ticket"),
        )

    def _build_observation(self, *, result_text: str = "", error: Optional[str] = None, scenario: Optional[str] = None, message: Optional[str] = None) -> IncidentObservation:
        grade = round(self._active_task.grade(), 4) if self._active_task else 0.0
        incident_state = self._active_task.get_incident_state() if self._active_task else {}
        self._update_state_snapshot()
        metadata = IncidentObservationMetadata(
            result=result_text,
            task=self._task_name,
            seed=self._seed,
            step=self._state.step_count,
            score=grade,
            score_breakdown=incident_state.get("score_breakdown", {}),
            incident_status=incident_state.get("incident_status", "unknown"),
            incident_state=incident_state,
            steps_remaining=incident_state.get("steps_remaining", 0),
            total_reward=round(self._total_reward, 4),
            grade=grade,
            scenario=scenario,
            message=message,
            max_steps=self._active_task.max_steps if self._active_task else 0,
            error=error,
        )
        return IncidentObservation(
            done=self._step_done,
            reward=round(self._step_reward, 4),
            metadata=metadata,
        )

    def reset(self, seed: Optional[int] = None, episode_id: Optional[str] = None, **kwargs: Any) -> IncidentObservation:
        self._task_name = kwargs.get("task_name", "easy")
        self._seed = int(seed if seed is not None else kwargs.get("seed", 0))

        task_cls = TASK_REGISTRY.get(self._task_name)
        if not task_cls:
            self._state = IncidentState(episode_id=episode_id or str(uuid4()), step_count=0)
            self._step_done = True
            self._step_reward = 0.0
            self._total_reward = 0.0
            return self._build_observation(
                result_text=f"Unknown task '{self._task_name}'. Valid tasks: {list(TASK_REGISTRY.keys())}",
                error=f"Unknown task '{self._task_name}'",
                message="Incident triage environment failed to initialize.",
            )

        self._active_task = task_cls(seed=self._seed)
        description = self._active_task.setup()
        self._state = IncidentState(
            episode_id=episode_id or str(uuid4()),
            step_count=0,
            task_name=self._task_name,
            seed=self._seed,
            max_steps=self._active_task.max_steps,
        )
        self._step_reward = 0.0
        self._step_done = False
        self._step_result = ""
        self._total_reward = 0.0
        return self._build_observation(
            result_text=description,
            scenario=description,
            message=f"Incident triage environment ready. Task: {self._task_name} (seed={self._seed})",
        )

    def _step_impl(self, action: Action, timeout_s: Optional[float] = None, **kwargs: Any) -> IncidentObservation:
        self._step_done = False
        self._step_reward = 0.0
        self._step_result = ""
        return self._build_observation(
            result_text=f"Unknown action type: {type(action).__name__}",
            error=f"Unknown action type: {type(action).__name__}",
        )

    def step(self, action: Action, timeout_s: Optional[float] = None, **kwargs: Any) -> Observation:
        self._state.step_count += 1
        self._step_reward = 0.0
        self._step_done = False
        self._step_result = ""

        super().step(action, timeout_s=timeout_s, **kwargs)

        if self._active_task and self._state.step_count >= self._active_task.max_steps:
            self._step_done = True

        return self._build_observation(result_text=self._step_result)

    async def step_async(self, action: Action, timeout_s: Optional[float] = None, **kwargs: Any) -> Observation:
        self._state.step_count += 1
        self._step_reward = 0.0
        self._step_done = False
        self._step_result = ""

        await super().step_async(action, timeout_s=timeout_s, **kwargs)

        if self._active_task and self._state.step_count >= self._active_task.max_steps:
            self._step_done = True

        return self._build_observation(result_text=self._step_result)

    @property
    def state(self) -> IncidentState:
        self._update_state_snapshot()
        return self._state
