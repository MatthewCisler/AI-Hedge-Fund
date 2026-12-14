"""Trade and order endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.schemas.trade import OrderCreate, OrderResponse, QueuedTradeResponse, TradeResponse
from app.services.trade_service import trade_service
from app.services.broker_service import broker_service
from app.core.config import settings

router = APIRouter()


@router.get("/broker/status")
def broker_status(_: int = Depends(get_current_user_id)) -> dict:
    snapshot = broker_service.account_snapshot()
    return {key: snapshot.get(key) for key in ("status", "connected", "mode", "failure_category") if key in snapshot}


@router.get("/broker/account")
def broker_account(user_id: int = Depends(get_current_user_id)) -> dict:
    if broker_service.is_configured() and settings.alpaca_owner_user_id != user_id:
        raise HTTPException(status_code=403, detail="Paper account is restricted to its configured owner.")
    return broker_service.account_snapshot()


@router.get("/orders", response_model=list[OrderResponse])
def list_orders(
    db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)
) -> list[OrderResponse]:
    return trade_service.list_orders(db, user_id)


@router.post("/orders/sync")
def synchronize_orders(
    db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)
) -> dict:
    """Refresh only the authenticated user's pending Alpaca paper orders."""
    return {"status": "ok", **trade_service.synchronize_orders(db, user_id=user_id)}


@router.post("/orders/validate")
def validate_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
) -> dict:
    try:
        result = trade_service.create_order(db, user_id, payload, execute=False)
        return result if isinstance(result, dict) else {"approved": False, "status": "error"}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/queued", response_model=list[QueuedTradeResponse])
def list_queued(
    db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)
) -> list[QueuedTradeResponse]:
    return trade_service.list_queued(db, user_id)


@router.get("", response_model=list[TradeResponse])
def list_trades(
    db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)
) -> list[TradeResponse]:
    return trade_service.list_trades(db, user_id)


@router.post("/orders", response_model=OrderResponse | QueuedTradeResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
) -> OrderResponse | QueuedTradeResponse:
    try:
        if payload.idempotency_key is None:
            raise ValueError("A unique confirmation idempotency_key is required.")
        return trade_service.create_order(db, user_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
