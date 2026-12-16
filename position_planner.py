import logging
import math
from typing import List, Optional
from dataclasses import dataclass
from config import PORTFOLIO_TOTAL_CAPITAL, MAX_POSITION_SIZE_PCT, MAX_DCA_STEPS
from predictor import (
    MultiHorizonSignal,
    ACTION_BUY,
    ACTION_SELL,
    ACTION_HOLD,
    classify_position_intent,
)

logger = logging.getLogger(__name__)

@dataclass
class DCAStep:
    trigger_price: float
    allocation_inr: float
    reason: str

@dataclass
class PositionPlan:
    symbol: str
    action: str
    total_allocated_inr: float
    max_allowed_inr: float
    ladder: List[DCAStep]
    planned_capital: float = 0.0
    stop_price: Optional[float] = None
    max_loss: float = 0.0
    risk_pct: float = 0.0
    position_intent: str = ""
    intent_notice: str = ""
    is_averaging_down: bool = False
    simulation_only: bool = True

class PositionPlanner:
    """
    Translates trading signals and dynamic price levels into a structured 
    risk-based position sizing and Dollar-Cost Averaging (DCA) plan.
    Incorporates stop loss, ATR volatility, max portfolio risk, and max capital constraints.
    """
    
    def __init__(
        self,
        portfolio_capital: float = PORTFOLIO_TOTAL_CAPITAL,
        max_position_pct: float = MAX_POSITION_SIZE_PCT,
        max_dca_steps: int = MAX_DCA_STEPS,
        max_portfolio_risk_pct: float = 0.02, # Max 2% total portfolio equity risk
    ):
        self.portfolio_capital = portfolio_capital
        self.max_position_pct = max_position_pct
        self.max_dca_steps = max_dca_steps
        self.max_portfolio_risk_pct = max_portfolio_risk_pct
        self.max_position_inr = self.portfolio_capital * self.max_position_pct
        self.max_risk_inr = self.portfolio_capital * self.max_portfolio_risk_pct

    def generate_plan(
        self,
        multi_signal: MultiHorizonSignal,
        current_price: float,
        current_position_inr: Optional[float] = 0.0,
        user_cost: Optional[float] = None,
        ma_level: Optional[float] = None,
        support_level: Optional[float] = None,
        stop_price: Optional[float] = None,
        atr: Optional[float] = None,
        account_cash: Optional[float] = None,
        committed_cash: Optional[float] = None,
        allow_short: bool = False,
        allow_averaging_down: bool = True,
        max_averaging_down_drawdown_pct: float = 0.25,
        require_account_facts: bool = False,
    ) -> PositionPlan:
        """
        Generates a risk-constrained DCA simulation ladder for BUY signals and
        unambiguous position intent for SELL/HOLD signals.

        - Simulation/planning output only; never constitutes order execution.
        - Enforces symbol position cap, free account cash (`account_cash - committed_cash`),
          and max portfolio equity risk (`max_portfolio_risk_pct`).
        - Guards averaging-down entries when `user_cost` indicates an underwater position.
        - Disambiguates SELL when holding inventory vs zero-holding cash equity accounts.
        """
        try:
            symbol = multi_signal.symbol
            signal_action = multi_signal.primary_action
            primary_sig = (
                multi_signal.signals.get(multi_signal.primary_horizon)
                if multi_signal.signals
                else None
            )
            model_lean = primary_sig.model_predicted_class if primary_sig else "FLAT"

            # Extract stop price from signal if not explicitly provided
            if stop_price is None and primary_sig and primary_sig.stop_loss:
                stop_price = primary_sig.stop_loss

            # Fail closed on missing/invalid price or negative portfolio inputs
            if (
                current_price is None
                or not math.isfinite(current_price)
                or current_price <= 0
            ):
                return PositionPlan(
                    symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                    max_allowed_inr=self.max_position_inr, ladder=[],
                    planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                    position_intent="INVALID_PRICE_FAIL_CLOSED",
                    intent_notice="Invalid or non-positive market price; allocation blocked.",
                )

            if current_position_inr is None:
                if require_account_facts:
                    return PositionPlan(
                        symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                        max_allowed_inr=self.max_position_inr, ladder=[],
                        planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                        position_intent="MISSING_ACCOUNT_FACTS",
                        intent_notice="Missing current holding value; cannot authorize capital allocation.",
                    )
                current_position_inr = 0.0

            if not math.isfinite(current_position_inr) or current_position_inr < 0:
                return PositionPlan(
                    symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                    max_allowed_inr=self.max_position_inr, ladder=[],
                    planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                    position_intent="INVALID_POSITION_VALUE",
                    intent_notice="Negative or invalid holding value; allocation blocked.",
                )

            if signal_action != ACTION_BUY:
                effective_action, intent, notice = classify_position_intent(
                    action=signal_action,
                    model_predicted_class=model_lean,
                    current_position_inr=current_position_inr,
                    allow_short=allow_short,
                )
                return PositionPlan(
                    symbol=symbol, action=effective_action, total_allocated_inr=0.0,
                    max_allowed_inr=self.max_position_inr, ladder=[],
                    planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                    position_intent=intent, intent_notice=notice,
                )

            # Check account cash availability
            if account_cash is None:
                if require_account_facts:
                    return PositionPlan(
                        symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                        max_allowed_inr=self.max_position_inr, ladder=[],
                        planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                        position_intent="MISSING_ACCOUNT_FACTS",
                        intent_notice="Account cash facts missing — cannot authorize capital allocation.",
                    )
                effective_cash = self.portfolio_capital
            else:
                if not math.isfinite(account_cash) or account_cash < 0:
                    return PositionPlan(
                        symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                        max_allowed_inr=self.max_position_inr, ladder=[],
                        planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                        position_intent="INVALID_ACCOUNT_CASH",
                        intent_notice="Invalid or negative account cash; allocation blocked.",
                    )
                effective_cash = account_cash

            clean_committed = 0.0 if committed_cash is None else committed_cash
            if not math.isfinite(clean_committed) or clean_committed < 0:
                return PositionPlan(
                    symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                    max_allowed_inr=self.max_position_inr, ladder=[],
                    planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                    position_intent="INVALID_COMMITTED_CASH",
                    intent_notice="Invalid committed cash; allocation blocked.",
                )

            # Cap 1: Remaining symbol position capacity
            remaining_symbol_cap = max(0.0, self.max_position_inr - current_position_inr)
            # Cap 2: Available free account cash
            free_account_cash = max(0.0, effective_cash - clean_committed)
            remaining_allocation = min(remaining_symbol_cap, free_account_cash)

            if remaining_allocation <= 0:
                notice = (
                    "Free account cash is ₹0.00; cannot allocate new capital."
                    if free_account_cash <= 0
                    else f"Symbol position already at/above ₹{self.max_position_inr:,.2f} cap."
                )
                logger.info(f"Position or cash capacity maxed out for {symbol}: {notice}")
                return PositionPlan(
                    symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                    max_allowed_inr=self.max_position_inr, ladder=[],
                    planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                    position_intent="CAPACITY_EXHAUSTED",
                    intent_notice=notice,
                )

            # Averaging-down check when user already holds inventory and supplied cost basis
            is_averaging_down = False
            averaging_notice = ""
            if current_position_inr > 0 and user_cost is not None and math.isfinite(user_cost) and user_cost > 0:
                if current_price < user_cost:
                    is_averaging_down = True
                    drawdown_pct = (user_cost - current_price) / user_cost
                    if not allow_averaging_down:
                        return PositionPlan(
                            symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                            max_allowed_inr=self.max_position_inr, ladder=[],
                            planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                            position_intent="AVERAGING_DOWN_DISABLED",
                            intent_notice=(
                                f"CMP ₹{current_price:,.2f} is {drawdown_pct:.1%} below user cost ₹{user_cost:,.2f}; "
                                "averaging down is disabled."
                            ),
                            is_averaging_down=True,
                        )
                    if drawdown_pct > max_averaging_down_drawdown_pct:
                        return PositionPlan(
                            symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                            max_allowed_inr=self.max_position_inr, ladder=[],
                            planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                            position_intent="AVERAGING_DOWN_DRAWDOWN_BLOCKED",
                            intent_notice=(
                                f"Position is down {drawdown_pct:.1%} from average cost ₹{user_cost:,.2f}, "
                                f"exceeding max averaging-down drawdown limit ({max_averaging_down_drawdown_pct:.0%})."
                            ),
                            is_averaging_down=True,
                        )
                    averaging_notice = (
                        f"Averaging down {drawdown_pct:.1%} below cost ₹{user_cost:,.2f}; "
                        "strictly capped by remaining symbol limit and portfolio risk budget."
                    )
                else:
                    averaging_notice = f"Scaling into profitable long above average cost ₹{user_cost:,.2f}."

            # Identify valid levels below current price for DCA
            levels = []
            if ma_level and math.isfinite(ma_level) and ma_level < current_price:
                levels.append((ma_level, "Moving Average"))
            if support_level and math.isfinite(support_level) and support_level < current_price:
                levels.append((support_level, "Support Band"))

            # Sort levels descending (closest to current price first)
            levels = sorted(levels, key=lambda x: x[0], reverse=True)

            # Fallback stop price based on lowest technical level, ATR, or 3% default
            if stop_price is None:
                if levels:
                    lowest_level = min(lvl for lvl, _ in levels)
                    stop_price = round(lowest_level * 0.95, 2)  # 5% below lowest DCA tranche
                elif atr and math.isfinite(atr) and atr > 0:
                    stop_price = round(max(0.01, current_price - (2.0 * atr)), 2)
                else:
                    stop_price = round(max(0.01, current_price * 0.97), 2)

            if stop_price >= current_price:
                return PositionPlan(
                    symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                    max_allowed_inr=self.max_position_inr, ladder=[],
                    planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                    position_intent="STOP_LOSS_BREACHED",
                    intent_notice=(
                        f"Current price ₹{current_price:,.2f} is at or below stop-loss ₹{stop_price:,.2f}; "
                        "new long/averaging-down entries blocked."
                    ),
                    is_averaging_down=is_averaging_down,
                )

            ladder: List[DCAStep] = []

            # Initial entry if no existing holding
            if current_position_inr == 0.0:
                ladder.append(DCAStep(trigger_price=current_price, allocation_inr=0.0, reason="Initial Entry (CMP)"))

            # Add dynamic technical levels strictly above stop_price
            for lvl, reason in levels:
                if lvl > stop_price:
                    prefix = "Averaging-Down DCA" if is_averaging_down else "DCA"
                    ladder.append(DCAStep(trigger_price=round(lvl, 2), allocation_inr=0.0, reason=f"{prefix} on {reason}"))

            # Limit to max allowed tranches
            ladder = ladder[:self.max_dca_steps]

            if not ladder:
                fallback_reason = (
                    "Averaging-Down Add (CMP)"
                    if is_averaging_down
                    else ("Add to Position (CMP)" if current_position_inr > 0 else "Initial Entry (CMP)")
                )
                ladder.append(DCAStep(trigger_price=current_price, allocation_inr=0.0, reason=fallback_reason))

            # Distribute allocation across the ladder (heavier at lower levels)
            n_steps = len(ladder)
            weights = [1.0 + (0.5 * i) for i in range(n_steps)]
            total_weight = sum(weights)

            def _distribute(capital: float) -> float:
                for i, step in enumerate(ladder):
                    step.allocation_inr = round(capital * (weights[i] / total_weight), 2)
                allocated_so_far = sum(s.allocation_inr for s in ladder[:-1])
                ladder[-1].allocation_inr = round(capital - allocated_so_far, 2)

                loss = 0.0
                for step in ladder:
                    if step.trigger_price > stop_price:
                        loss_fraction = (step.trigger_price - stop_price) / step.trigger_price
                        loss += step.allocation_inr * loss_fraction
                return loss

            total_loss = _distribute(remaining_allocation)

            # Enforce max portfolio equity risk budget (`self.max_risk_inr`)
            risk_cap_notice = ""
            if self.max_risk_inr > 0 and total_loss > self.max_risk_inr:
                scale = self.max_risk_inr / total_loss
                capped_allocation = round(remaining_allocation * scale, 2)
                if capped_allocation <= 0:
                    return PositionPlan(
                        symbol=symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                        max_allowed_inr=self.max_position_inr, ladder=[],
                        planned_capital=0.0, stop_price=stop_price, max_loss=0.0, risk_pct=0.0,
                        position_intent="RISK_BUDGET_EXHAUSTED",
                        intent_notice="Trade stop distance exceeds portfolio equity risk budget.",
                        is_averaging_down=is_averaging_down,
                    )
                remaining_allocation = capped_allocation
                total_loss = _distribute(remaining_allocation)
                risk_cap_notice = (
                    f"Allocation scaled to ₹{remaining_allocation:,.2f} to respect "
                    f"{self.max_portfolio_risk_pct:.1%} max portfolio risk cap."
                )

            planned_capital = round(sum(step.allocation_inr for step in ladder), 2)
            max_loss = round(total_loss, 2)
            risk_pct = round((max_loss / self.portfolio_capital) * 100.0, 3) if self.portfolio_capital > 0 else 0.0

            if is_averaging_down:
                pos_intent = "AVERAGE_DOWN_LONG"
            elif current_position_inr > 0:
                pos_intent = "ADD_TO_LONG"
            else:
                pos_intent = "OPEN_LONG"

            notices = [n for n in [averaging_notice, risk_cap_notice] if n]
            intent_notice = " ".join(notices) if notices else (
                f"Simulation plan only: allocate ₹{planned_capital:,.2f} across {len(ladder)} step(s) with stop at ₹{stop_price:,.2f}."
            )

            return PositionPlan(
                symbol=symbol, action=ACTION_BUY,
                total_allocated_inr=remaining_allocation,
                max_allowed_inr=self.max_position_inr,
                ladder=ladder,
                planned_capital=planned_capital,
                stop_price=stop_price,
                max_loss=max_loss,
                risk_pct=risk_pct,
                position_intent=pos_intent,
                intent_notice=intent_notice,
                is_averaging_down=is_averaging_down,
                simulation_only=True,
            )

        except Exception as e:
            logger.error(f"Failed to generate position plan for {multi_signal.symbol}: {e}")
            return PositionPlan(
                symbol=multi_signal.symbol, action=ACTION_HOLD, total_allocated_inr=0.0,
                max_allowed_inr=0.0, ladder=[], planned_capital=0.0, stop_price=None, max_loss=0.0, risk_pct=0.0,
                position_intent="PLANNER_ERROR_FAIL_CLOSED",
                intent_notice=f"Position planning failed safely: {e}",
            )

if __name__ == "__main__":
    from datetime import datetime
    
    print("\n=== POSITION PLANNER SELF-TEST ===")
    planner = PositionPlanner(portfolio_capital=10_00_000, max_position_pct=0.10)
    
    # Mock some data
    multi_buy = MultiHorizonSignal(
        symbol="RELIANCE", timestamp=datetime.now(), signals={},
        primary_action=ACTION_BUY, primary_horizon="1D", reasoning=[]
    )
    multi_hold = MultiHorizonSignal(
        symbol="RELIANCE", timestamp=datetime.now(), signals={},
        primary_action=ACTION_HOLD, primary_horizon="1D", reasoning=[]
    )
    
    # Scenario A: BUY signal, no existing position, valid technical levels below CMP
    plan_a = planner.generate_plan(
        multi_signal=multi_buy, current_price=2500.0, current_position_inr=0.0,
        ma_level=2400.0, support_level=2300.0, account_cash=10_00_000.0
    )
    print(f"Scenario A (BUY, new position): Action={plan_a.action}, Total Allocated={plan_a.total_allocated_inr}")
    for i, step in enumerate(plan_a.ladder):
        print(f"  Step {i+1}: Buy at {step.trigger_price} INR -> {step.allocation_inr} ({step.reason})")
    assert plan_a.total_allocated_inr == 1_00_000
    assert len(plan_a.ladder) == 3
    assert plan_a.planned_capital == 1_00_000
    assert plan_a.stop_price is not None
    assert plan_a.max_loss > 0.0
    assert plan_a.risk_pct > 0.0
    print(f"  Plan A Risk: Stop={plan_a.stop_price}, Max Loss={plan_a.max_loss} INR, Portfolio Risk={plan_a.risk_pct}%")
    
    # Scenario B: BUY signal, half position already filled, only 1 technical level below CMP
    plan_b = planner.generate_plan(
        multi_signal=multi_buy, current_price=2500.0, current_position_inr=50_000.0,
        ma_level=2400.0, support_level=2600.0, account_cash=10_00_000.0 # Support is above CMP, should be ignored
    )
    print(f"\nScenario B (BUY, existing position): Action={plan_b.action}, Total Allocated={plan_b.total_allocated_inr}")
    for i, step in enumerate(plan_b.ladder):
        print(f"  Step {i+1}: Buy at {step.trigger_price} INR -> {step.allocation_inr} ({step.reason})")
    assert plan_b.total_allocated_inr == 50_000
    assert len(plan_b.ladder) == 1
    assert plan_b.ladder[0].trigger_price == 2400.0
    assert plan_b.max_loss > 0.0
    
    # Scenario C: HOLD signal
    plan_c = planner.generate_plan(multi_signal=multi_hold, current_price=2500.0)
    print(f"\nScenario C (HOLD): Action={plan_c.action}, Total Allocated={plan_c.total_allocated_inr}, Steps={len(plan_c.ladder)}")
    assert plan_c.action == ACTION_HOLD
    assert len(plan_c.ladder) == 0
    assert plan_c.max_loss == 0.0
    assert plan_c.risk_pct == 0.0
    
    print("\nSTATUS: PASS")
