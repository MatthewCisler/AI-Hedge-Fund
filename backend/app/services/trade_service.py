"""Trade proposal, validation, queueing, and paper execution."""

from datetime import datetime, timezone, timedelta
from functools import wraps
from hashlib import sha256
from threading import RLock
from uuid import uuid4
import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.order import Order, OrderRequest, QueuedTrade, Trade
from app.models.ai_decision import AIDecision
from app.models.portfolio import Portfolio, Position
from app.schemas.trade import OrderCreate
from app.services.broker_service import broker_service
from app.services.market_schedule import market_schedule_service
from app.services.rules_engine import rules_engine_service


_execution_lock = RLock()


def serialized(function):
    """One production worker; serialize scheduler and HTTP accounting transactions."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        with _execution_lock:
            return function(*args, **kwargs)
    return wrapped


class TradeService:
    @serialized
    def create_order(self, db: Session, user_id: int, payload: OrderCreate, *, execute: bool = True, queued_id: int | None = None) -> Order | QueuedTrade | dict:
        db.expire_all()
        portfolio = db.scalar(
            select(Portfolio).where(Portfolio.id == payload.portfolio_id, Portfolio.user_id == user_id)
        )
        if not portfolio or not portfolio.rules:
            raise ValueError("Portfolio not found.")
        execution_mode = "alpaca-paper" if broker_service.is_configured() else "demo-simulation"
        request_id = sha256(f"{user_id}:{payload.idempotency_key or uuid4()}".encode()).hexdigest()[:48]
        fingerprint = payload.model_dump(mode="json", exclude={"idempotency_key"})
        receipt = db.get(OrderRequest, request_id) if execute else None
        if receipt:
            if receipt.payload != fingerprint:
                raise ValueError("This confirmation key was already used for a different order.")
            previous = db.get(Order, receipt.order_id) if receipt.order_id else db.get(QueuedTrade, receipt.queued_trade_id) if receipt.queued_trade_id else None
            if previous and previous.portfolio_id == portfolio.id:
                return previous
            raise ValueError("This confirmation was canceled or is awaiting reconciliation; do not resubmit.")
        if queued_id is not None:
            queued = db.get(QueuedTrade, queued_id)
            confirmation = db.scalar(select(OrderRequest).where(OrderRequest.queued_trade_id == queued_id))
            if not queued or queued.portfolio_id != portfolio.id:
                raise ValueError("Queued confirmation not found.")
            if not confirmation or queued.execution_mode != execution_mode:
                raise ValueError("Queue lacks a confirmation for this broker mode. Clear it and review a new order.")
        if broker_service.is_configured():
            from app.core.config import settings
            if settings.alpaca_owner_user_id != user_id:
                raise ValueError("This user is not authorized for the configured paper brokerage account.")
        decision = self._get_linked_decision(db, user_id, payload)
        if not portfolio.is_active:
            raise ValueError("Portfolio is paused. Resume it before placing an order.")

        ticker = payload.ticker.upper().strip()
        if portfolio.rules.allowed_tickers and ticker not in portfolio.rules.allowed_tickers:
            raise ValueError("Ticker is not in this portfolio's allowed ticker list.")
        if ticker in portfolio.rules.blocked_tickers:
            raise ValueError("Ticker is blocked by this portfolio's rules.")
        position = db.scalar(select(Position).where(Position.portfolio_id == portfolio.id, Position.ticker == ticker))
        pending_sell_quantity = float(db.scalar(
            select(func.coalesce(func.sum(Order.quantity - Order.accounted_quantity), 0)).where(
                Order.portfolio_id == portfolio.id,
                Order.ticker == ticker,
                Order.side == "sell",
                Order.status == "submitted",
            )
        ) or 0)
        queued_items = list(db.scalars(select(QueuedTrade).where(QueuedTrade.portfolio_id == portfolio.id)).all())
        queued_items = [item for item in queued_items if item.id != queued_id]
        pending_sell_quantity += sum(item.quantity for item in queued_items if item.ticker == ticker and item.side == "sell")
        if payload.side == "sell" and (
            not position or float(position.quantity) - pending_sell_quantity < payload.quantity
        ):
            raise ValueError("Sell quantity exceeds the available paper position.")
        asset_valid, asset_name, asset_type = broker_service.asset_is_tradable_us_equity_or_etf(ticker)
        if not asset_valid:
            raise ValueError("Only tradable U.S. stocks and ETFs are allowed.")
        price_context = broker_service.price_snapshot(ticker)
        if price_context["price"] is None or (price_context["stale"] and market_schedule_service.is_market_open()):
            raise ValueError("A fresh broker price is unavailable. No order was submitted.")
        price = float(price_context["price"])
        average_volume = broker_service.average_daily_volume(ticker)
        start_of_day = market_schedule_service.now_ct().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        daily_trade_count = db.scalar(
            select(func.count(Order.id)).where(Order.portfolio_id == portfolio.id, Order.created_at >= start_of_day)
        )
        cooldown_cutoff = rules_engine_service.cooldown_cutoff(portfolio.rules.cooldown_minutes_per_ticker)
        recent_trade_exists = (
            db.scalar(
                select(Order)
                .where(
                    Order.portfolio_id == portfolio.id,
                    Order.ticker == ticker,
                    Order.created_at >= cooldown_cutoff,
                )
                .limit(1)
            )
            is not None
        )
        pending_ticker_buy_value = float(db.scalar(
            select(func.coalesce(func.sum((Order.quantity - Order.accounted_quantity) * Order.requested_price), 0)).where(
                Order.portfolio_id == portfolio.id,
                Order.ticker == ticker,
                Order.side == "buy",
                Order.status == "submitted",
            )
        ) or 0)
        pending_buy_value = float(db.scalar(
            select(func.coalesce(func.sum((Order.quantity - Order.accounted_quantity) * Order.requested_price), 0)).where(
                Order.portfolio_id == portfolio.id,
                Order.side == "buy",
                Order.status == "submitted",
            )
        ) or 0)
        pending_ticker_buy_value += sum(item.quantity * price for item in queued_items if item.side == "buy" and item.ticker == ticker)
        for item in queued_items:
            if item.side == "buy":
                quote = broker_service.price_snapshot(item.ticker)
                if quote["price"] is None:
                    raise ValueError("Cannot value existing queued reservations. Retry when market data is available.")
                pending_buy_value += item.quantity * quote["price"]
        validation = rules_engine_service.validate_trade_idea(
            portfolio=portfolio,
            rules=portfolio.rules,
            ticker=ticker,
            side=payload.side,
            quantity=payload.quantity,
            estimated_price=price,
            average_volume=average_volume,
            asset_type=asset_type or "stock",
            existing_position_value=(position.market_value if position else 0) + pending_ticker_buy_value,
            daily_trade_count=int(daily_trade_count or 0) + len(queued_items),
            recent_trade_exists=(recent_trade_exists and portfolio.rules.cooldown_minutes_per_ticker > 0) or any(item.ticker == ticker for item in queued_items),
        )

        week_start = start_of_day - timedelta(days=start_of_day.weekday())
        weekly_count = db.scalar(select(func.count(Order.id)).where(Order.portfolio_id == portfolio.id, Order.created_at >= week_start)) or 0
        if weekly_count + len(queued_items) >= portfolio.rules.max_weekly_trades:
            validation.approved = False
            validation.reasons.append("Maximum weekly trade count reached.")
        if payload.side == "buy":
            required_reserve = float(portfolio.current_value) * (portfolio.rules.cash_reserve_pct / 100)
            if float(portfolio.cash_balance) - pending_buy_value - (price * payload.quantity) < required_reserve:
                validation.approved = False
                validation.reasons.append("Cash reserve rule would be breached.")

        if payload.side == "buy":
            sector = position.sector if position and position.sector else "Unclassified"
            sector_value = sum(float(item.market_value) for item in portfolio.positions if (item.sector or "Unclassified") == sector)
            # Reserve all pending buys conservatively when sector metadata is incomplete.
            projected_sector_value = sector_value + pending_buy_value + price * payload.quantity
            if projected_sector_value / float(portfolio.current_value or portfolio.initial_investment) * 100 > portfolio.rules.sector_concentration_limit:
                validation.approved = False
                validation.reasons.append("Sector concentration limit would be exceeded.")

        if not validation.approved:
            if decision:
                decision.rules_result = {"status": "rejected", "approved": False, "reasons": validation.reasons}
                db.commit()
            raise ValueError("; ".join(validation.reasons))

        preview = {
            "approved": True,
            "status": "approved",
            "reasons": validation.reasons or ["All deterministic rules passed."],
            "portfolio_id": portfolio.id,
            "ticker": ticker,
            "side": payload.side,
            "quantity": payload.quantity,
            "estimated_price": price,
            "market_data": price_context,
            "estimated_dollar_amount": price * payload.quantity,
            "portfolio_cash": float(portfolio.cash_balance),
            "resulting_position_pct": (((float(position.market_value) if position else 0) + (price * payload.quantity if payload.side == "buy" else -(price * payload.quantity))) / float(portfolio.current_value or portfolio.initial_investment) * 100),
            "queue_for_next_open": validation.queue_for_next_open,
            "ai_decision_id": decision.id if decision else None,
            "ai_confidence": decision.confidence_score if decision else None,
            "ai_reasoning": decision.explanation if decision else None,
        }
        if decision:
            decision.rules_result = {"status": "approved", "approved": True, "reasons": preview["reasons"], "preview": {key: preview[key] for key in ("estimated_price", "estimated_dollar_amount", "resulting_position_pct")}}
            db.commit()
        if not execute:
            return preview

        if queued_id is not None and validation.queue_for_next_open:
            raise ValueError("Market is still closed; confirmed order remains queued.")
        receipt = OrderRequest(id=request_id, user_id=user_id, payload=fingerprint)
        db.add(receipt)

        if validation.queue_for_next_open and validation.approved:
            queued = QueuedTrade(
                portfolio_id=portfolio.id,
                ticker=ticker,
                side=payload.side,
                quantity=payload.quantity,
                reason="; ".join(validation.reasons),
                execute_on_market_open=True,
                execution_mode=execution_mode,
                ai_decision_id=decision.id if decision else None,
            )
            db.add(queued)
            db.flush()
            receipt.queued_trade_id = queued.id
            db.commit()
            db.refresh(queued)
            return queued

        order = Order(
            portfolio_id=portfolio.id,
            ticker=ticker,
            side=payload.side,
            quantity=payload.quantity,
            order_type="market",
            status="submitted",
            requested_price=price,
            ai_decision_id=decision.id if decision else None,
            submitted_at=datetime.now(timezone.utc),
            client_order_id=request_id,
            submitted_payload={
                **payload.model_dump(mode="json"),
                "market_data": price_context,
                "rules_result": preview,
                "recommendation": {"id": decision.id, "provider": decision.provider, "model": decision.model_name,
                    "created_at": decision.created_at.isoformat(), "rationale": decision.explanation,
                    "input_snapshot": decision.input_snapshot} if decision else None,
                "asset_name": asset_name,
                "asset_type": asset_type,
            },
        )
        db.add(order)
        db.flush()
        receipt.order_id = order.id
        if queued_id is not None:
            for queued_receipt in db.scalars(select(OrderRequest).where(OrderRequest.queued_trade_id == queued_id)).all():
                queued_receipt.order_id = order.id
                queued_receipt.queued_trade_id = None
        # Persist intent before contacting the broker. An ambiguous response is reconciled, never blindly retried.
        db.commit()

        broker_result = broker_service.submit_market_order(
            ticker=ticker, side=payload.side, quantity=payload.quantity, client_order_id=request_id
        )
        order.status = "submitted"
        order.broker_order_id = broker_result.broker_order_id
        order.rejection_reason = None if broker_result.status != "rejected" else broker_result.message

        order.submitted_payload = {
            **(order.submitted_payload or {}),
            "broker_status": broker_result.raw_status,
            "simulated": broker_result.simulated,
        }
        try:
            if broker_result.filled_quantity > 0 or (broker_result.simulated and broker_result.status == "filled"):
                fill_price = (broker_result.filled_average_price or price) if broker_result.simulated else (broker_result.filled_average_price or 0)
                fill_quantity = broker_result.filled_quantity or (payload.quantity if broker_result.simulated else 0)
                self._record_fill(
                    db, order, portfolio, position, fill_quantity, fill_price, asset_name, asset_type,
                    "Local simulated paper fill." if broker_result.simulated else "Confirmed Alpaca paper fill.",
                )
            if broker_result.status == "filled" and order.accounted_quantity < order.quantity - 1e-8:
                raise ValueError("Incomplete fill evidence.")
            order.status = "submitted" if broker_result.status == "unavailable" else broker_result.status
        except ValueError:
            order.status = "submitted"
            order.submitted_payload = {**order.submitted_payload, "reconciliation_required": True}

        db.commit()
        db.refresh(order)
        return order

    @serialized
    def synchronize_orders(self, db: Session, user_id: int | None = None) -> dict[str, int]:
        db.expire_all()
        stmt = select(Order).join(Portfolio, Portfolio.id == Order.portfolio_id).where(
            Order.status == "submitted"
        )
        if user_id is not None:
            stmt = stmt.where(Portfolio.user_id == user_id)
        orders = list(db.scalars(stmt).all())
        result = {"checked": 0, "filled": 0, "canceled": 0, "rejected": 0, "pending": 0, "errors": 0}
        for order in orders:
            result["checked"] += 1
            broker_result = broker_service.get_order(order.broker_order_id) if order.broker_order_id else broker_service.get_order_by_client_id(order.client_order_id or "")
            if broker_result.broker_order_id:
                order.broker_order_id = broker_result.broker_order_id
            if broker_result.status == "unavailable":
                result["errors"] += 1
                continue
            payload = order.submitted_payload or {}
            order.submitted_payload = {
                **payload,
                "broker_status": broker_result.raw_status,
                "filled_quantity": broker_result.filled_quantity,
                "filled_average_price": broker_result.filled_average_price,
            }
            if broker_result.filled_quantity > 0:
                portfolio = db.get(Portfolio, order.portfolio_id)
                position = db.scalar(select(Position).where(Position.portfolio_id == order.portfolio_id, Position.ticker == order.ticker))
                try:
                    self._record_fill(db, order, portfolio, position, broker_result.filled_quantity,
                                      broker_result.filled_average_price or 0, payload.get("asset_name"),
                                      payload.get("asset_type"), "Cumulative confirmed Alpaca paper executions.")
                except ValueError:
                    result["errors"] += 1
                    continue
            if broker_result.status == "filled" and order.accounted_quantity < order.quantity - 1e-8:
                result["errors"] += 1
                continue
            order.status = broker_result.status
            if order.status == "filled":
                order.filled_at = datetime.now(timezone.utc)
            if order.status == "rejected":
                order.rejection_reason = "Paper broker rejected this order."
            result[order.status if order.status in {"filled", "canceled", "rejected"} else "pending"] += 1
        db.commit()
        return result

    def _record_fill(
        self, db: Session, order: Order, portfolio: Portfolio, position: Position | None,
        quantity: float, fill_price: float, asset_name: str | None, asset_type: str | None, notes: str,
    ) -> None:
        if not math.isfinite(quantity) or not math.isfinite(fill_price) or quantity < 0 or fill_price <= 0 or quantity > order.quantity + 1e-8:
            raise ValueError("Invalid cumulative broker execution.")
        old_quantity = float(order.accounted_quantity or 0)
        old_notional = float(order.accounted_notional or 0)
        if quantity <= old_quantity + 1e-8:
            return  # repeated or out-of-order event
        notional = quantity * fill_price
        delta_quantity = quantity - old_quantity
        delta_notional = notional - old_notional
        if delta_notional <= 0:
            raise ValueError("Nonmonotonic cumulative broker notional.")
        if order.side == "sell" and (not position or position.quantity + 1e-8 < delta_quantity):
            raise ValueError("Broker sell exceeds recorded holdings; manual reconciliation required.")
        trade = db.scalar(select(Trade).where(Trade.order_id == order.id))
        if not trade:
            trade = Trade(order_id=order.id, portfolio_id=portfolio.id, ticker=order.ticker,
                          side=order.side, quantity=0, fill_price=0, notes=notes)
            db.add(trade)
        if order.side == "sell":
            trade.realized_pnl = float(trade.realized_pnl or 0) + delta_notional - delta_quantity * position.average_cost
        self._apply_fill(db, portfolio, position, order.ticker, order.side, delta_quantity,
                         delta_notional / delta_quantity, asset_name, asset_type)
        trade.quantity = quantity
        trade.fill_price = fill_price
        order.accounted_quantity = quantity
        order.accounted_notional = notional
        if quantity >= order.quantity - 1e-8:
            order.filled_at = datetime.now(timezone.utc)
        db.flush()

    def _get_linked_decision(self, db: Session, user_id: int, payload: OrderCreate) -> AIDecision | None:
        if payload.ai_decision_id is None:
            return None
        decision = db.scalar(
            select(AIDecision).join(Portfolio, Portfolio.id == AIDecision.portfolio_id).where(
                AIDecision.id == payload.ai_decision_id,
                AIDecision.portfolio_id == payload.portfolio_id,
                Portfolio.user_id == user_id,
            )
        )
        if not decision:
            raise ValueError("AI decision not found for this portfolio.")
        if decision.provider != "ollama" or decision.analysis_status != "completed":
            raise ValueError("Only completed Ollama recommendations can be executed.")
        if decision.action_suggestion not in {"buy", "sell"}:
            raise ValueError("This AI decision is not an executable buy or sell recommendation.")
        if decision.ticker != payload.ticker.upper().strip() or decision.action_suggestion != payload.side:
            raise ValueError("Order must match the linked AI recommendation.")
        return decision

    def _apply_fill(
        self,
        db: Session,
        portfolio: Portfolio,
        position: Position | None,
        ticker: str,
        side: str,
        quantity: float,
        fill_price: float,
        asset_name: str | None,
        asset_type: str | None,
    ) -> None:
        trade_value = quantity * fill_price
        if side == "buy":
            portfolio.cash_balance = float(portfolio.cash_balance) - trade_value
            if not position:
                position = Position(
                    portfolio_id=portfolio.id,
                    ticker=ticker,
                    asset_name=asset_name,
                    asset_type=asset_type or "stock",
                    quantity=0,
                    average_cost=0,
                )
                db.add(position)
                portfolio.positions.append(position)
            new_quantity = float(position.quantity) + quantity
            existing_cost = float(position.average_cost) * float(position.quantity)
            position.average_cost = (existing_cost + trade_value) / new_quantity if new_quantity else 0
            position.quantity = new_quantity
        else:
            if position:
                position.quantity = max(0, float(position.quantity) - quantity)
            portfolio.cash_balance = float(portfolio.cash_balance) + trade_value
        if position:
            position.market_price = fill_price
            position.market_value = float(position.quantity) * fill_price
            position.unrealized_pnl = position.market_value - (float(position.average_cost) * float(position.quantity))
        portfolio.current_value = float(portfolio.cash_balance) + sum(float(pos.market_value) for pos in portfolio.positions)

    def list_orders(self, db: Session, user_id: int) -> list[Order]:
        stmt = (
            select(Order)
            .join(Portfolio, Portfolio.id == Order.portfolio_id)
            .where(Portfolio.user_id == user_id)
            .order_by(Order.created_at.desc())
        )
        return list(db.scalars(stmt).all())

    def list_queued(self, db: Session, user_id: int) -> list[QueuedTrade]:
        stmt = (
            select(QueuedTrade)
            .join(Portfolio, Portfolio.id == QueuedTrade.portfolio_id)
            .where(Portfolio.user_id == user_id)
            .order_by(QueuedTrade.created_at.desc())
        )
        return list(db.scalars(stmt).all())

    def list_trades(self, db: Session, user_id: int) -> list[Trade]:
        stmt = (
            select(Trade)
            .join(Portfolio, Portfolio.id == Trade.portfolio_id)
            .where(Portfolio.user_id == user_id)
            .order_by(Trade.created_at.desc())
        )
        return list(db.scalars(stmt).all())


trade_service = TradeService()
