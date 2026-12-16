import pandas as pd
from fastapi.testclient import TestClient

import api as api_module
from app import format_confidence_display
from narrative_builder import NarrativeBuilder
from scalping import ScalpSetup
from tests.fs_02.fixtures.prediction_signal import (
    get_specimen_multi_signal,
    get_specimen_signal,
)


def test_f40_calibrated_vs_raw_score_distinction():
    sig = get_specimen_signal()
    sig.raw_confidence = 0.8
    sig.risk_adjusted_confidence = 0.6
    sig.agreement_fraction = 0.5
    sig.calibrated_confidence = 0.55
    sig.suppressed = False

    multi = get_specimen_multi_signal()
    multi.signals["INTRADAY"] = sig

    narrative = NarrativeBuilder().build_stock_narrative(multi)
    assert "calibrated probability 55.0%" in narrative
    assert "80.0% confidence" not in narrative


def test_f40_calibrated_none_vs_zero():
    sig_none = get_specimen_signal()
    sig_none.calibrated_confidence = None
    sig_none.suppressed = False

    sig_zero = get_specimen_signal()
    sig_zero.calibrated_confidence = 0.0
    sig_zero.suppressed = False

    multi_none = get_specimen_multi_signal()
    multi_none.signals["INTRADAY"] = sig_none

    multi_zero = get_specimen_multi_signal()
    multi_zero.signals["INTRADAY"] = sig_zero

    narrative_none = NarrativeBuilder().build_stock_narrative(multi_none)
    narrative_zero = NarrativeBuilder().build_stock_narrative(multi_zero)

    assert "calibrated probability: unavailable" in narrative_none
    assert "80.0%" not in narrative_none  # Raw score must not appear as a percentage
    assert "raw model score 0.80/1.00" in narrative_none
    assert "calibrated probability 0.0%" in narrative_zero


def test_f40_humanize_reasoning_strips_raw_score_leakage():
    reasons = [
        "Ensemble model lean: UP (raw model score 0.80, model agreement 75%).",
        "Fallback note referencing raw confidence 0.82 in text.",
        "Global risk level: NORMAL",
    ]
    humanized = api_module.humanize_reasoning(reasons)

    assert humanized[0] == "The AI models are predicting an upward trend."
    assert "80%" not in humanized[0]
    assert "0.82" not in humanized[1]
    assert "uncalibrated model score" in humanized[1]


def test_f40_scalping_ranking_score_vs_calibrated_probability(monkeypatch):
    setup = ScalpSetup(
        symbol="RELIANCE",
        action="BUY",
        entry_price=2500.0,
        target_price=2530.0,
        stop_loss=2485.0,
        confidence=64.0,
        risk_reward_ratio=2.0,
        reasoning=["Intraday ranking score: 0.64 (64.0 composite index, uncalibrated; calibrated probability: unavailable)."],
        ranking_score=64.0,
        calibrated_probability=None,
        is_calibrated=False,
    )
    monkeypatch.setattr(api_module.scalping_engine, "find_opportunities", lambda limit=5: [setup])

    client = TestClient(api_module.app)
    resp = client.get("/api/scalping")
    assert resp.status_code == 200
    payload = resp.json()
    item = payload["setups"][0]
    assert item["ranking_score"] == 64.0
    assert item["calibrated_probability"] is None
    assert item["confidence"] is None
    assert item["is_calibrated"] is False
    assert item["score_type"] == "UNCALIBRATED_RANKING_SCORE"


def test_f40_app_format_confidence_display():
    sig_uncal = get_specimen_signal()
    sig_uncal.calibrated_confidence = None
    display_uncal = format_confidence_display(sig_uncal)
    assert "not yet calibrated" in display_uncal
    assert "0.8" not in display_uncal
    assert "80%" not in display_uncal

    sig_cal = get_specimen_signal()
    sig_cal.calibrated_confidence = 0.0
    display_zero = format_confidence_display(sig_cal)
    assert "0%" in display_zero
