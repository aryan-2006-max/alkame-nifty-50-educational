from fastapi import APIRouter, Depends, HTTPException, Query

from human_insight_manager import HumanInsightManager
from backend.dependencies import get_insight_manager
from backend.schemas import OverrideHistoryResponse, OverrideRequest, OverrideResponse

router = APIRouter(prefix="/override", tags=["overrides"])


@router.get("/{symbol}", response_model=OverrideHistoryResponse)
def get_overrides_for_symbol(
    symbol: str,
    limit: int = Query(default=20, ge=1, le=100, description="Max override records to return."),
    insight_manager: HumanInsightManager = Depends(get_insight_manager),
):
    clean_symbol = symbol.upper().strip()
    records = insight_manager.get_overrides(symbol=clean_symbol, limit=limit)
    return OverrideHistoryResponse(
        symbol=clean_symbol,
        count=len(records),
        overrides=[
            OverrideResponse(
                id=r.id,
                symbol=r.symbol,
                timestamp=r.timestamp,
                original_action=r.original_action,
                overridden_action=r.overridden_action,
                reason=r.reason,
                created_by=r.created_by,
            )
            for r in records
        ],
    )


@router.post("", response_model=OverrideResponse)
def create_override(
    payload: OverrideRequest,
    insight_manager: HumanInsightManager = Depends(get_insight_manager),
):
    override_id = insight_manager.record_override(
        symbol=payload.symbol,
        original_action=payload.original_action,
        overridden_action=payload.overridden_action,
        reason=payload.reason,
        created_by=payload.created_by,
    )

    if override_id is None:
        raise HTTPException(
            status_code=400,
            detail="Override was rejected — check that symbol, actions, and reason are valid.",
        )

    return OverrideResponse(
        id=override_id,
        symbol=payload.symbol,
        original_action=payload.original_action,
        overridden_action=payload.overridden_action,
        reason=payload.reason,
        created_by=payload.created_by,
    )
