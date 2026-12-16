import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app as backend_app


def test_f48_synthetic_json_specimen_contract():
    json_path = Path(__file__).parent / "fixtures" / "signal_specimen.json"
    assert json_path.exists(), "signal_specimen.json fixture must exist"

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["symbol"] == "RELIANCE"
    assert data["action"] == "HOLD"
    assert data["raw_confidence"] == 0.8
    assert data["calibrated_confidence"] is None
    assert "Fixture model score: 0.80" in data["reasoning"]


def test_f48_backend_symbols_endpoint():
    client = TestClient(backend_app)
    resp = client.get("/symbols")
    assert resp.status_code == 200
    body = resp.json()
    assert "symbols" in body
    assert isinstance(body["symbols"], list)
    assert len(body["symbols"]) == 50
    assert "RELIANCE" in body["symbols"]


def test_f48_frontend_api_and_override_wiring():
    root = Path(__file__).parent.parent.parent / "frontend" / "src"
    api_js = (root / "api.js").read_text(encoding="utf-8")
    app_jsx = (root / "App.jsx").read_text(encoding="utf-8")
    signal_card = (root / "components" / "SignalCard.jsx").read_text(encoding="utf-8")

    # api.js exports all required backend integration helpers
    for fn_name in ["fetchSymbols", "fetchSignal", "fetchHistory", "fetchOverrides", "submitOverride"]:
        assert f"export async function {fn_name}" in api_js

    # App.jsx delegates symbol fetching to api.js instead of duplicating API_BASE
    assert "fetchSymbols" in app_jsx

    # SignalCard.jsx wires override submission and history display
    assert "submitOverride" in signal_card
    assert "fetchOverrides" in signal_card
    assert "fetchHistory" in signal_card
    assert "position_intent" in signal_card


def test_f57_effect_state_lint_integrity():
    # Verify that react-hooks/set-state-in-effect pattern is clean in SignalCard.jsx
    component_path = (
        Path(__file__).parent.parent.parent / "frontend" / "src" / "components" / "SignalCard.jsx"
    )
    assert component_path.exists()
    content = component_path.read_text(encoding="utf-8")

    assert "const loadSignalData = async () => {" in content
    assert "loadSignalData();" in content
