"""
FastAPI application for the Incident Triage Environment.

Usage:
    uvicorn server.app:app --host 0.0.0.0 --port 8000
"""

from fastapi.responses import JSONResponse

try:
    from openenv.core.env_server.http_server import create_app
    from openenv.core.env_server.mcp_types import CallToolAction, CallToolObservation
    from .environment import IncidentTriageEnvironment
except ImportError:
    from openenv.core.env_server.http_server import create_app
    from openenv.core.env_server.mcp_types import CallToolAction, CallToolObservation
    from server.environment import IncidentTriageEnvironment

app = create_app(
    IncidentTriageEnvironment,
    CallToolAction,
    CallToolObservation,
    env_name="incident_triage_env",
)


@app.get("/", include_in_schema=False)
def root():
    """Return a lightweight homepage so the HF Space root path is healthy."""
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
    """Entry point for direct execution."""
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
