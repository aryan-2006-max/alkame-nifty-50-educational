from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


ActionType = Literal["BUY", "SELL", "HOLD"]


class SymbolsResponse(BaseModel):
    symbols: List[str]


class EventOut(BaseModel):
    event_id: str
    scope: str                     # MARKET | SECTOR | STOCK
    headline_or_label: str
    sentiment_score: Optional[float] = None
    magnitude_estimate: str


class SignalResponse(BaseModel):
    symbol: str
    timestamp: datetime
    horizon: str = "INTRADAY"
    action: str                    # BUY | SELL | HOLD
    model_predicted_class: str      # UP | DOWN | FLAT
    directional_bias: str = "FLAT"
    position_intent: str = "HOLD_OR_WAIT"
    position_intent_summary: str = ""
    raw_confidence: float
    risk_adjusted_confidence: float
    calibrated_confidence: Optional[float] = Field(
        default=None,
        description="Null until enough real history exists to trust this number — "
                     "the frontend MUST show a plain warning instead of a fake percentage when this is null.",
    )
    agreement_fraction: float
    downside_summary: str
    upside_summary: str
    reasoning: List[str] = []
    contributing_events: List[EventOut] = []
    global_risk_level: str
    risk_toggle_enabled: bool
    is_safe_to_trade_live: bool
    data_stale: bool
    suppressed: bool
    suppression_reasons: List[str] = []
    target_price: Optional[float] = None
    stop_loss: Optional[float] = None
    peak_potential_price: Optional[float] = None


class PredictionRecordOut(BaseModel):
    id: int
    symbol: str
    timestamp: str
    action: str
    model_predicted_class: str
    raw_confidence: float
    risk_adjusted_confidence: float
    calibrated_confidence: Optional[float] = None
    agreement_fraction: float
    outcome_resolved: bool
    outcome_correct: Optional[bool] = None
    outcome_actual_class: Optional[str] = None
    resolved_at: Optional[str] = None


class HistoryResponse(BaseModel):
    symbol: str
    count: int
    predictions: List[PredictionRecordOut]


class OverrideRequest(BaseModel):
    """What the frontend sends when a trader overrides a signal."""
    symbol: str = Field(..., min_length=1)
    original_action: ActionType
    overridden_action: ActionType
    reason: str = Field(..., min_length=1, description="Mandatory — an empty or whitespace-only reason is rejected.")
    created_by: str = "default_trader"

    @field_validator("symbol", mode="before")
    @classmethod
    def _clean_symbol(cls, v: str) -> str:
        clean = (v or "").strip().upper()
        if not clean:
            raise ValueError("symbol must not be blank.")
        return clean

    @field_validator("original_action", "overridden_action", mode="before")
    @classmethod
    def _clean_action(cls, v: str) -> str:
        return (v or "").strip().upper()

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, v: str) -> str:
        clean = (v or "").strip()
        if not clean:
            raise ValueError("reason must not be blank.")
        return clean

    @field_validator("created_by", mode="before")
    @classmethod
    def _clean_created_by(cls, v: Optional[str]) -> str:
        clean = (v or "").strip()
        return clean or "default_trader"


class OverrideResponse(BaseModel):
    id: int
    symbol: str
    timestamp: Optional[str] = None
    original_action: str
    overridden_action: str
    reason: str
    created_by: str


class OverrideHistoryResponse(BaseModel):
    symbol: str
    count: int
    overrides: List[OverrideResponse]


class ErrorResponse(BaseModel):
    detail: str
