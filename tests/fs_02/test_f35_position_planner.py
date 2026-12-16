from narrative_builder import NarrativeBuilder
from position_planner import ACTION_BUY, ACTION_HOLD, PositionPlanner
from tests.fs_02.fixtures.prediction_signal import get_specimen_multi_signal


def test_f35_position_planner_normal_cap_calculation():
    # Capital = 10,000 INR, 10% cap = 1,000 INR
    # Held = 400 INR -> remaining symbol cap = 600 INR
    # Total cash = 700 INR, committed = 500 INR -> free cash = 200 INR
    # Added allocation = min(600, 200) = 200 INR
    planner = PositionPlanner(portfolio_capital=10_000.0, max_position_pct=0.10)
    multi = get_specimen_multi_signal()
    multi.primary_action = ACTION_BUY

    plan = planner.generate_plan(
        multi_signal=multi,
        current_price=100.0,
        current_position_inr=400.0,
        ma_level=98.0,
        support_level=97.0,
        account_cash=700.0,
        committed_cash=500.0,
    )

    assert plan.action == ACTION_BUY
    assert plan.total_allocated_inr == 200.0
    assert plan.planned_capital == 200.0
    assert plan.position_intent == "ADD_TO_LONG"
    assert plan.simulation_only is True


def test_f35_position_planner_missing_account_facts():
    planner = PositionPlanner(portfolio_capital=10_000.0, max_position_pct=0.10)
    multi = get_specimen_multi_signal()
    multi.primary_action = ACTION_BUY

    # Explicit require_account_facts=True with account_cash=None must block allocation
    plan_missing = planner.generate_plan(
        multi_signal=multi,
        current_price=100.0,
        current_position_inr=400.0,
        account_cash=None,
        require_account_facts=True,
    )
    assert plan_missing.action == ACTION_HOLD
    assert plan_missing.total_allocated_inr == 0.0
    assert plan_missing.ladder == []
    assert plan_missing.position_intent == "MISSING_ACCOUNT_FACTS"

    # Zero free account cash (account_cash=0.0) cannot authorize allocation
    plan_zero = planner.generate_plan(
        multi_signal=multi,
        current_price=100.0,
        current_position_inr=400.0,
        account_cash=0.0,
    )
    assert plan_zero.action == ACTION_HOLD
    assert plan_zero.total_allocated_inr == 0.0
    assert plan_zero.ladder == []


def test_f35_position_planner_position_at_cap():
    planner = PositionPlanner(portfolio_capital=10_000.0, max_position_pct=0.10)
    multi = get_specimen_multi_signal()
    multi.primary_action = ACTION_BUY

    # Position already at max cap 1,000 INR
    plan = planner.generate_plan(
        multi_signal=multi,
        current_price=100.0,
        current_position_inr=1000.0,
        account_cash=10_000.0,
        committed_cash=0.0,
    )

    assert plan.action == ACTION_HOLD
    assert plan.total_allocated_inr == 0.0
    assert plan.position_intent == "CAPACITY_EXHAUSTED"


def test_f35_averaging_down_within_and_beyond_limits():
    planner = PositionPlanner(portfolio_capital=100_000.0, max_position_pct=0.20)
    multi = get_specimen_multi_signal()
    multi.primary_action = ACTION_BUY
    multi.signals["INTRADAY"].stop_loss = None  # let planner derive stop below levels

    # Underwater by 10% (user_cost=100, CMP=90): allowed when within 25% limit
    plan_ok = planner.generate_plan(
        multi_signal=multi,
        current_price=90.0,
        current_position_inr=5_000.0,
        user_cost=100.0,
        account_cash=50_000.0,
        committed_cash=0.0,
    )
    assert plan_ok.action == ACTION_BUY
    assert plan_ok.is_averaging_down is True
    assert plan_ok.position_intent == "AVERAGE_DOWN_LONG"
    assert all("Initial Entry" not in step.reason for step in plan_ok.ladder)
    assert "Averaging down" in plan_ok.intent_notice

    # Underwater by 35% (user_cost=100, CMP=65): blocked by default 25% drawdown limit
    plan_blocked = planner.generate_plan(
        multi_signal=multi,
        current_price=65.0,
        current_position_inr=5_000.0,
        user_cost=100.0,
        account_cash=50_000.0,
    )
    assert plan_blocked.action == ACTION_HOLD
    assert plan_blocked.planned_capital == 0.0
    assert plan_blocked.position_intent == "AVERAGING_DOWN_DRAWDOWN_BLOCKED"

    # Disabled averaging down explicitly
    plan_disabled = planner.generate_plan(
        multi_signal=multi,
        current_price=90.0,
        current_position_inr=5_000.0,
        user_cost=100.0,
        account_cash=50_000.0,
        allow_averaging_down=False,
    )
    assert plan_disabled.action == ACTION_HOLD
    assert plan_disabled.planned_capital == 0.0
    assert plan_disabled.position_intent == "AVERAGING_DOWN_DISABLED"


def test_f35_stop_loss_breached_and_portfolio_risk_budget_cap():
    planner = PositionPlanner(
        portfolio_capital=100_000.0, max_position_pct=0.50, max_portfolio_risk_pct=0.02
    )
    multi = get_specimen_multi_signal()
    multi.primary_action = ACTION_BUY

    # Stop loss >= current_price must fail closed
    plan_breached = planner.generate_plan(
        multi_signal=multi,
        current_price=98.0,
        stop_price=99.0,
        account_cash=100_000.0,
    )
    assert plan_breached.action == ACTION_HOLD
    assert plan_breached.planned_capital == 0.0
    assert plan_breached.position_intent == "STOP_LOSS_BREACHED"

    # Wide stop (CMP=100, stop=80 -> 20% stop loss distance).
    # Symbol cap is 50,000 INR, which would lose 10,000 INR (10% > 2% budget=2,000 INR).
    # Planner must scale allocation down so max_loss <= 2,000 INR (risk_pct <= 2.0%).
    plan_capped = planner.generate_plan(
        multi_signal=multi,
        current_price=100.0,
        stop_price=80.0,
        account_cash=100_000.0,
    )
    assert plan_capped.action == ACTION_BUY
    assert plan_capped.max_loss <= 2_000.01
    assert plan_capped.risk_pct <= 2.0


def test_f35_narrative_builder_score_wording_and_plan_context():
    builder = NarrativeBuilder()
    planner = PositionPlanner(portfolio_capital=100_000.0, max_position_pct=0.10)
    multi = get_specimen_multi_signal()
    multi.signals["INTRADAY"].suppressed = False
    multi.primary_action = ACTION_BUY

    plan = planner.generate_plan(
        multi_signal=multi,
        current_price=100.0,
        stop_price=95.0,
        account_cash=50_000.0,
    )
    narrative = builder.build_stock_narrative(multi, position_plan=plan)
    assert "80% confidence" not in narrative
    assert "calibrated probability: unavailable" in narrative
    assert "Simulation/planning guidance only" in narrative
    assert "10,000.00" in narrative
