"""FastAPI app for the incident triage environment."""

from fastapi import Body
from fastapi.responses import JSONResponse

try:
    from openenv.core.env_server import http_server as openenv_http_server
    from openenv.core.env_server.http_server import create_app
    from .environment import IncidentTriageEnvironment
    from .models import (
        IncidentAction,
        IncidentObservation,
        IncidentResetRequest,
        IncidentResetResponse,
        IncidentState,
        IncidentStepRequest,
        IncidentStepResponse,
        serialize_incident_observation,
    )
except ImportError:
    from openenv.core.env_server import http_server as openenv_http_server
    from openenv.core.env_server.http_server import create_app
    from server.environment import IncidentTriageEnvironment
    from server.models import (
        IncidentAction,
        IncidentObservation,
        IncidentResetRequest,
        IncidentResetResponse,
        IncidentState,
        IncidentStepRequest,
        IncidentStepResponse,
        serialize_incident_observation,
    )

openenv_http_server.State = IncidentState
openenv_http_server.ResetRequest = IncidentResetRequest
openenv_http_server.serialize_observation = serialize_incident_observation

app = create_app(
    IncidentTriageEnvironment,
    IncidentAction,
    IncidentObservation,
    env_name="incident_triage_env",
)

app.router.routes = [
    route
    for route in app.router.routes
    if getattr(route, "path", None) not in {"/reset", "/step", "/state"}
]

_http_env = IncidentTriageEnvironment()


@app.post("/reset", response_model=IncidentResetResponse)
def reset(request: IncidentResetRequest = Body(default_factory=IncidentResetRequest)):
    observation = _http_env.reset(**request.model_dump(exclude_unset=True))
    return IncidentResetResponse(**serialize_incident_observation(observation))


@app.post("/step", response_model=IncidentStepResponse)
def step(request: IncidentStepRequest):
    observation = _http_env.step(request.action, timeout_s=request.timeout_s)
    return IncidentStepResponse(**serialize_incident_observation(observation))


@app.get("/state", response_model=IncidentState)
def state():
    return _http_env.state


@app.get("/", include_in_schema=False)
def root():
    return JSONResponse(
        {
            "name": "incident_triage_env",
            "status": "healthy",
            "docs": "/docs",
            "health": "/health",
            "schema": "/schema",
        }
    )


def main():
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
