from fastapi.testclient import TestClient

from backend.dependencies import get_data_fetcher, get_history_manager, get_predictor
from backend.main import app as backend_app
from position_planner import PositionPlanner
from predictor import ACTION_HOLD, ACTION_SELL, CLASS_TO_ACTION
from tests.fs_02.fixtures.prediction_signal import (
    get_specimen_multi_signal,
    get_specimen_signal,
)


def test_f36_down_forecast_long_holding():
    planner = PositionPlanner(portfolio_capital=10_00_000, max_position_pct=0.10)
    multi = get_specimen_multi_signal()
    multi.primary_action = ACTION_SELL

    # 100 shares held @ 2500 CMP = 250,000 INR position
    plan = planner.generate_plan(
        multi_signal=multi,
        current_price=2500.0,
        current_position_inr=250_000.0,
        account_cash=500_000.0,
    )

    assert plan.action == ACTION_SELL
    assert plan.position_intent == "EXIT_OR_REDUCE_LONG"
    assert "reduce or exit" in plan.intent_notice.lower()
    assert plan.total_allocated_inr == 0.0  # SELL does not allocate new capital
    assert plan.ladder == []


def test_f36_down_forecast_zero_holding_cash_equity():
    planner = PositionPlanner(portfolio_capital=10_00_000, max_position_pct=0.10)
    multi = get_specimen_multi_signal()
    multi.primary_action = ACTION_SELL

    # Zero shares held in cash-equity mode (allow_short=False):
    # Must NOT emit an unconditional SELL of non-existent inventory
    plan = planner.generate_plan(
        multi_signal=multi,
        current_price=2500.0,
        current_position_inr=0.0,
        account_cash=500_000.0,
        allow_short=False,
    )

    assert plan.action == ACTION_HOLD
    assert plan.position_intent == "AVOID_ENTRY_NO_HOLDING"
    assert "short selling is disabled" in plan.intent_notice.lower()
    assert plan.total_allocated_inr == 0.0
    assert plan.ladder == []


def test_f36_down_forecast_zero_holding_allow_short():
    planner = PositionPlanner(portfolio_capital=10_00_000, max_position_pct=0.10)
    multi = get_specimen_multi_signal()
    multi.primary_action = ACTION_SELL

    plan = planner.generate_plan(
        multi_signal=multi,
        current_price=2500.0,
        current_position_inr=0.0,
        account_cash=500_000.0,
        allow_short=True,
    )

    assert plan.action == ACTION_SELL
    assert plan.position_intent == "OPEN_SHORT"
    assert plan.total_allocated_inr == 0.0
    assert plan.ladder == []


def test_f36_class_to_action_mapping_integrity():
    assert CLASS_TO_ACTION["UP"] == "BUY"
    assert CLASS_TO_ACTION["DOWN"] == "SELL"
    assert CLASS_TO_ACTION["FLAT"] == "HOLD"


def test_f36_backend_signal_response_includes_position_intent():
    import pandas as pd

    class StubFetcher:
        def fetch_ohlcv(self, ticker, **kwargs):
            return pd.DataFrame({"Close": [2500.0, 2490.0]})

        def fetch_nifty_index(self):
            return pd.DataFrame({"Close": [24000.0, 23950.0]})

    class StubHistory:
        def build_calibration_dataset(self, symbol):
            return pd.DataFrame()

        def save_prediction(self, signal):
            return 1

    class StubPredictor:
        def generate_signal(self, **kwargs):
            sig = get_specimen_signal()
            sig.action = ACTION_SELL
            sig.model_predicted_class = "DOWN"
            sig.directional_bias = "DOWN"
            sig.position_intent = "EXIT_LONG_OR_AVOID_ENTRY"
            sig.position_intent_summary = (
                "Bearish SELL signal: exit/trim longs or stay flat if holding 0 shares."
            )
            sig.suppressed = False
            sig.is_safe_to_trade_live = True
            return sig

    backend_app.dependency_overrides[get_data_fetcher] = lambda: StubFetcher()
    backend_app.dependency_overrides[get_history_manager] = lambda: StubHistory()
    backend_app.dependency_overrides[get_predictor] = lambda: StubPredictor()

    try:
        client = TestClient(backend_app)
        resp = client.get("/signal/RELIANCE")
        assert resp.status_code == 200
        body = resp.json()
        assert body["action"] == "SELL"
        assert body["directional_bias"] == "DOWN"
        assert body["position_intent"] == "EXIT_LONG_OR_AVOID_ENTRY"
        assert "stay flat" in body["position_intent_summary"].lower()
        assert body["target_price"] == 102.0
        assert body["stop_loss"] == 99.0
    finally:
        backend_app.dependency_overrides.clear()
