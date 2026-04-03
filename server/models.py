"""Typed models for the incident triage environment."""

from __future__ import annotations

from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from openenv.core.env_server.mcp_types import CallToolAction
from openenv.core.env_server.types import Observation, ResetRequest, State

IncidentStatus = Literal["resolved", "degraded", "critical", "unknown"]
TicketStatus = Literal["investigating", "identified", "monitoring", "resolved"]

ToolName = Literal[
    "view_alerts",
    "check_service",
    "check_logs",
    "check_metrics",
    "check_config",
    "update_config",
    "restart_service",
    "rollback_service",
    "run_diagnostic",
    "test_service",
    "view_dashboard",
    "view_deploy_history",
    "lookup_runbook",
    "view_recent_incidents",
    "check_ownership",
    "update_ticket",
]

VALID_DIAGNOSTICS = {"connectivity", "disk", "memory", "cpu", "dns", "ssl"}
VALID_TICKET_STATUSES = {"investigating", "identified", "monitoring", "resolved"}

REQUIRED_ARGUMENTS = {
    "view_alerts": set(),
    "check_service": {"name"},
    "check_logs": {"name"},
    "check_metrics": {"name"},
    "check_config": {"name"},
    "update_config": {"name", "key", "value"},
    "restart_service": {"name"},
    "rollback_service": {"name"},
    "run_diagnostic": {"name", "check"},
    "test_service": {"name"},
    "view_dashboard": set(),
    "view_deploy_history": {"name"},
    "lookup_runbook": {"name"},
    "view_recent_incidents": {"name"},
    "check_ownership": {"name"},
    "update_ticket": {"status", "note"},
}

ALLOWED_ARGUMENTS = {
    **REQUIRED_ARGUMENTS,
    "view_dashboard": {"name"},
}


class ServiceSnapshot(BaseModel):
    """Structured snapshot for a single service."""

    model_config = ConfigDict(extra="forbid")

    status: str
    cpu: float
    memory: float
    latency_p99: int
    error_rate: float
    connections: int


class IncidentAlert(BaseModel):
    """Typed alert model."""

    model_config = ConfigDict(extra="forbid")

    id: str
    severity: str
    service: str
    message: str
    triggered_at: str
    status: str


class IncidentTicketUpdate(BaseModel):
    """Timeline entry for the active incident ticket."""

    model_config = ConfigDict(extra="forbid")

    at: str
    author: str
    status: str
    note: str


class IncidentTicket(BaseModel):
    """Active incident ticket."""

    model_config = ConfigDict(extra="forbid")

    id: str
    severity: str
    status: str
    summary: str
    owner: str
    updates: list[IncidentTicketUpdate] = Field(default_factory=list)


class IncidentStateSnapshot(BaseModel):
    """Structured incident view included in observations."""

    model_config = ConfigDict(extra="forbid")

    services: Dict[str, ServiceSnapshot] = Field(default_factory=dict)
    alerts: list[IncidentAlert] = Field(default_factory=list)
    active_alerts: int = 0
    steps_remaining: int = 0
    score_so_far: float = 0.0
    score_breakdown: Dict[str, bool] = Field(default_factory=dict)
    incident_status: IncidentStatus = "unknown"
    ticket: Optional[IncidentTicket] = None


class IncidentObservationMetadata(BaseModel):
    """Typed metadata contract returned by the environment."""

    model_config = ConfigDict(extra="allow")

    result: str = ""
    task: str = "none"
    seed: Optional[int] = None
    step: int = 0
    score: float = 0.0
    score_breakdown: Dict[str, bool] = Field(default_factory=dict)
    incident_status: IncidentStatus = "unknown"
    incident_state: IncidentStateSnapshot = Field(default_factory=IncidentStateSnapshot)
    steps_remaining: int = 0
    total_reward: float = 0.0
    grade: float = 0.0
    scenario: Optional[str] = None
    message: Optional[str] = None
    max_steps: Optional[int] = None
    error: Optional[str] = None


class IncidentObservation(Observation):
    """Typed observation used by the incident triage environment."""

    model_config = ConfigDict(extra="forbid")

    metadata: IncidentObservationMetadata = Field(
        default_factory=IncidentObservationMetadata
    )


class IncidentState(State):
    """Typed environment state surfaced through /state and /schema."""

    model_config = ConfigDict(extra="forbid")

    task_name: str = "none"
    seed: int = 0
    max_steps: int = 0
    incident_status: IncidentStatus = "unknown"
    services: Dict[str, ServiceSnapshot] = Field(default_factory=dict)
    active_alerts: int = 0
    alerts: list[IncidentAlert] = Field(default_factory=list)
    score_breakdown: Dict[str, bool] = Field(default_factory=dict)
    steps_remaining: int = 0
    total_reward: float = 0.0
    ticket: Optional[IncidentTicket] = None


class IncidentResetRequest(ResetRequest):
    """Reset request with explicit task ownership in the public schema."""

    task_name: Literal["easy", "medium", "hard"] = Field(
        default="easy",
        description="Task to load when resetting the environment.",
    )


class IncidentAction(CallToolAction):
    """Repo-owned typed action model for incident tool calls."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"type": "call_tool", "tool_name": "view_alerts", "arguments": {}},
                {
                    "type": "call_tool",
                    "tool_name": "update_config",
                    "arguments": {
                        "name": "load-balancer",
                        "key": "health_check_port",
                        "value": "8080",
                    },
                },
            ]
        },
    )

    tool_name: ToolName
    arguments: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_arguments(self) -> "IncidentAction":
        required = REQUIRED_ARGUMENTS[self.tool_name]
        allowed = ALLOWED_ARGUMENTS[self.tool_name]
        provided = set(self.arguments)

        missing = sorted(required - provided)
        if missing:
            raise ValueError(
                f"{self.tool_name} is missing required arguments: {', '.join(missing)}"
            )

        unexpected = sorted(provided - allowed)
        if unexpected:
            raise ValueError(
                f"{self.tool_name} received unexpected arguments: {', '.join(unexpected)}"
            )

        for field_name in required:
            value = self.arguments.get(field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"{self.tool_name}.{field_name} must be a non-empty string"
                )

        if self.tool_name == "run_diagnostic":
            check = self.arguments.get("check")
            if check not in VALID_DIAGNOSTICS:
                allowed_checks = ", ".join(sorted(VALID_DIAGNOSTICS))
                raise ValueError(
                    f"run_diagnostic.check must be one of: {allowed_checks}"
                )

        if self.tool_name == "update_ticket":
            status = self.arguments.get("status")
            if status not in VALID_TICKET_STATUSES:
                allowed_statuses = ", ".join(sorted(VALID_TICKET_STATUSES))
                raise ValueError(
                    f"update_ticket.status must be one of: {allowed_statuses}"
                )

        return self


class IncidentStepRequest(BaseModel):
    """Typed HTTP request body for step()."""

    model_config = ConfigDict(extra="forbid")

    action: IncidentAction
    timeout_s: Optional[float] = Field(default=None, gt=0)
    request_id: Optional[str] = Field(default=None, max_length=255)


class IncidentResetResponse(BaseModel):
    """Typed response model for reset()."""

    model_config = ConfigDict(extra="forbid")

    observation: IncidentObservation
    reward: Optional[float] = None
    done: bool = False


class IncidentStepResponse(BaseModel):
    """Typed response model for step()."""

    model_config = ConfigDict(extra="forbid")

    observation: IncidentObservation
    reward: Optional[float] = None
    done: bool = False


def serialize_incident_observation(observation: Observation) -> Dict[str, Any]:
    """Preserve typed metadata in HTTP responses."""

    obs_dict = observation.model_dump(exclude={"reward", "done"})
    return {
        "observation": obs_dict,
        "reward": observation.reward,
        "done": observation.done,
    }
