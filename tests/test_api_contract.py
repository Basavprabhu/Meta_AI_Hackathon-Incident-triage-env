"""API contract tests for the FastAPI/OpenEnv surface."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from server.app import app


client = TestClient(app)


def test_schema_uses_repo_owned_models():
    response = client.get("/schema")
    assert response.status_code == 200
    body = response.json()
    tool_names = body["action"]["properties"]["tool_name"]["enum"]
    assert "view_dashboard" in tool_names
    assert "update_ticket" in tool_names
    assert "task_name" in body["state"]["properties"]


def test_openapi_exposes_typed_incident_models():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schemas = response.json()["components"]["schemas"]
    assert "IncidentAction" in schemas
    assert "IncidentObservation" in schemas
    assert "IncidentState" in schemas
    assert "IncidentResetResponse" in schemas
    assert "IncidentStepResponse" in schemas


def test_reset_returns_typed_metadata():
    response = client.post("/reset", json={"task_name": "hard", "seed": 1})
    assert response.status_code == 200
    body = response.json()
    observation = body["observation"]
    assert observation["metadata"]["task"] == "hard"
    assert observation["metadata"]["seed"] == 1
    assert "incident_state" in observation["metadata"]


def test_step_accepts_action_wrapper():
    client.post("/reset", json={"task_name": "easy", "seed": 0})
    response = client.post(
        "/step",
        json={"action": {"type": "call_tool", "tool_name": "view_alerts", "arguments": {}}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["observation"]["metadata"]["task"] == "easy"
    assert "ACTIVE ALERTS" in body["observation"]["metadata"]["result"]
