import pytest
from fastapi.testclient import TestClient
from forge.ui.app import app

client = TestClient(app)

def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["service"] == "ForgeAI"

def test_list_runs():
    res = client.get("/api/runs")
    assert res.status_code == 200
    runs = res.json()["runs"]
    run_ids = [r["id"] for r in runs]
    assert "demo_hr" in run_ids
    assert "demo_procurement" in run_ids

def test_get_run_details():
    res = client.get("/api/runs/demo_hr")
    assert res.status_code == 200
    data = res.json()
    assert "agent_spec" in data
    assert "scorecard" in data
    assert "requirements" in data

def test_get_evals():
    res = client.get("/api/runs/demo_hr/evals")
    assert res.status_code == 200
    data = res.json()
    assert len(data.get("cases", [])) >= 20

def test_chat():
    res = client.post("/api/chat", json={
        "run_name": "demo_hr",
        "message": "How many days of annual leave?"
    })
    assert res.status_code == 200
    data = res.json()
    assert "answer" in data
    assert len(data["answer"]) > 10
    assert "citations" in data
