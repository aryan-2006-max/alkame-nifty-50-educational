import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.dependencies import get_insight_manager
from backend.main import app as backend_app
from human_insight_manager import HumanInsightManager
from predictor import ACTION_BUY, ACTION_HOLD, ACTION_SELL
from tests.fs_02.fixtures.prediction_signal import get_specimen_signal


def test_f05_override_normal_case():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_human_insight.db"
        manager = HumanInsightManager(db_path=db_path)

        orig_sig = get_specimen_signal()
        orig_sig.horizon = "3D"
        orig_sig.action = ACTION_BUY

        overridden = manager.apply_override_to_signal(
            signal=orig_sig,
            overridden_action=ACTION_HOLD,
            reason="Reduce exposure",
            created_by="Alice",
        )

        # Verify effective decision and audit agree
        assert overridden.action == ACTION_HOLD
        assert overridden.horizon == "3D"
        assert overridden.symbol == "RELIANCE"
        assert overridden.position_intent == "HOLD_OR_WAIT"
        assert any("HUMAN OVERRIDE" in r and "by Alice" in r for r in overridden.reasoning)

        # Verify audit persistence
        overrides = manager.get_overrides("RELIANCE")
        assert len(overrides) == 1
        assert overrides[0].original_action == ACTION_BUY
        assert overrides[0].overridden_action == ACTION_HOLD
        assert overrides[0].reason == "Reduce exposure"
        assert overrides[0].created_by == "Alice"


def test_f05_override_boundary_context_preservation():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_human_insight.db"
        manager = HumanInsightManager(db_path=db_path)

        orig_sig = get_specimen_signal()
        orig_sig.target_price = 102.0
        orig_sig.stop_loss = 99.0
        orig_sig.peak_potential_price = 103.0
        orig_sig.suppressed = True
        orig_sig.suppression_reasons = ["Test gate active"]

        overridden = manager.apply_override_to_signal(
            signal=orig_sig,
            overridden_action=ACTION_SELL,
            reason="Fixture risk review",
            created_by="Bob",
        )

        # Check target/stop/peak and suppression context preserved
        assert overridden.target_price == 102.0
        assert overridden.stop_loss == 99.0
        assert overridden.peak_potential_price == 103.0
        assert overridden.suppressed is True
        assert overridden.suppression_reasons == ["Test gate active"]
        assert overridden.model_predicted_class == orig_sig.model_predicted_class


def test_f05_override_blank_reason_rejection():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_human_insight.db"
        manager = HumanInsightManager(db_path=db_path)

        orig_sig = get_specimen_signal()

        # Blank/whitespace reason should raise ValueError and not record
        with pytest.raises(ValueError, match="reason is mandatory"):
            manager.apply_override_to_signal(orig_sig, ACTION_SELL, "   ", "Alice")

        overrides = manager.get_overrides("RELIANCE")
        assert len(overrides) == 0


def test_f05_override_invalid_action_rejection():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_human_insight.db"
        manager = HumanInsightManager(db_path=db_path)

        orig_sig = get_specimen_signal()

        with pytest.raises(ValueError, match="Invalid override action"):
            manager.apply_override_to_signal(orig_sig, "INVALID_ACT", "Valid reason", "Alice")

        assert manager.get_overrides("RELIANCE") == []


def test_f05_override_persistence_failure_simulation(monkeypatch):
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_human_insight.db"
        manager = HumanInsightManager(db_path=db_path)

        orig_sig = get_specimen_signal()

        # Monkeypatch record_override to simulate DB failure
        monkeypatch.setattr(manager, "record_override", lambda *args, **kwargs: None)

        with pytest.raises(ValueError, match="Failed to record override"):
            manager.apply_override_to_signal(orig_sig, ACTION_SELL, "Valid reason", "Alice")


def test_f05_backend_override_api_roundtrip():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_api_override.db"
        manager = HumanInsightManager(db_path=db_path)
        backend_app.dependency_overrides[get_insight_manager] = lambda: manager

        try:
            client = TestClient(backend_app)

            # Whitespace-only reason must be rejected (422)
            bad_resp = client.post(
                "/override",
                json={
                    "symbol": "reliance",
                    "original_action": "HOLD",
                    "overridden_action": "BUY",
                    "reason": "   ",
                    "created_by": "Alice",
                },
            )
            assert bad_resp.status_code == 422

            # Invalid action must be rejected (422)
            bad_act = client.post(
                "/override",
                json={
                    "symbol": "RELIANCE",
                    "original_action": "HOLD",
                    "overridden_action": "SHORT",
                    "reason": "Invalid action test",
                },
            )
            assert bad_act.status_code == 422

            # Valid override persists and is queryable via GET /override/{symbol}
            ok_resp = client.post(
                "/override",
                json={
                    "symbol": "reliance",
                    "original_action": "HOLD",
                    "overridden_action": "BUY",
                    "reason": "Confirmed breakout volume",
                    "created_by": "Alice",
                },
            )
            assert ok_resp.status_code == 200
            data = ok_resp.json()
            assert data["symbol"] == "RELIANCE"
            assert data["overridden_action"] == "BUY"

            hist_resp = client.get("/override/reliance")
            assert hist_resp.status_code == 200
            hist_data = hist_resp.json()
            assert hist_data["symbol"] == "RELIANCE"
            assert hist_data["count"] == 1
            assert hist_data["overrides"][0]["reason"] == "Confirmed breakout volume"
        finally:
            backend_app.dependency_overrides.clear()
