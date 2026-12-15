"""Isolated, simulated paper-broker accounting and safety regressions."""
import unittest
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
from unittest.mock import patch
import httpx
from sqlalchemy import select, func
from app.db.init_db import create_database_schema
from app.db.session import SessionLocal
from app.models.order import Order, QueuedTrade, Trade
from app.models.daily_report import DailyReport
from app.models.portfolio import Position
from app.models.user import User
from app.schemas.portfolio import PortfolioCreate, PortfolioRuleUpdate
from app.schemas.trade import OrderCreate
from app.services.portfolio_service import portfolio_service
from app.services.trade_service import trade_service
from app.services.broker_service import BrokerOrderResult, AlpacaPaperBrokerService
from app.services.benchmark_service import benchmark_service
from app.services.report_service import report_service


class PaperLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        create_database_schema()

    def setUp(self):
        self.db = SessionLocal()
        self.addCleanup(self.db.close)
        user = User(email=f"lifecycle-{uuid4()}@example.com", password_hash="unusable-test-hash")
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        self.portfolio = portfolio_service.create(self.db, user.id, PortfolioCreate(name="Lifecycle", initial_investment=10000))
        portfolio_service.update_rules(self.db, user.id, self.portfolio.id, PortfolioRuleUpdate(
            cooldown_minutes_per_ticker=0, max_daily_trades=20, max_weekly_trades=100,
            minimum_liquidity_volume=0, max_position_size_pct=100, cash_reserve_pct=0))
        market = patch("app.services.market_schedule.market_schedule_service.is_market_open", return_value=True)
        market.start()
        self.addCleanup(market.stop)

    def payload(self, **kwargs):
        return OrderCreate(portfolio_id=self.portfolio.id, ticker="SPY", side="buy", quantity=10,
                           idempotency_key=uuid4(), **kwargs)

    def submit_pending(self, payload=None):
        with patch("app.services.trade_service.broker_service.submit_market_order", return_value=BrokerOrderResult(status="submitted", broker_order_id=str(uuid4()))):
            return trade_service.create_order(self.db, self.user_id, payload or self.payload())

    def event(self, order, status, quantity, price):
        event = BrokerOrderResult(status=status, broker_order_id=order.broker_order_id,
                                  filled_quantity=quantity, filled_average_price=price)
        with patch("app.services.trade_service.broker_service.get_order", return_value=event):
            return trade_service.synchronize_orders(self.db, self.user_id)

    def test_partial_buy_repeated_events_and_cancel(self):
        order = self.submit_pending()
        self.event(order, "submitted", 4, 100)
        self.event(order, "submitted", 4, 100)
        self.assertEqual(float(self.portfolio.cash_balance), 9600)
        self.event(order, "canceled", 6, 110)
        self.assertEqual(float(self.portfolio.cash_balance), 9340)
        self.assertEqual(self.db.scalar(select(Position).where(Position.portfolio_id == self.portfolio.id)).quantity, 6)
        trade = self.db.scalar(select(Trade).where(Trade.order_id == order.id))
        self.assertEqual((trade.quantity, trade.fill_price, order.status), (6, 110, "canceled"))
        self.assertEqual(self.db.scalar(select(func.count(Trade.id)).where(Trade.order_id == order.id)), 1)

    def test_partial_sell_incremental_cash_and_realized_pnl(self):
        buy = self.submit_pending()
        self.event(buy, "filled", 10, 100)
        payload = self.payload().model_copy(update={"side": "sell"})
        sell = self.submit_pending(payload)
        self.event(sell, "submitted", 4, 110)
        self.event(sell, "submitted", 2, 110)  # older event must not double-apply
        self.event(sell, "filled", 10, 120)
        self.assertEqual(float(self.portfolio.cash_balance), 10200)
        trade = self.db.scalar(select(Trade).where(Trade.order_id == sell.id))
        self.assertEqual(trade.realized_pnl, 200)
        self.assertEqual(self.db.scalar(select(Position).where(Position.portfolio_id == self.portfolio.id)).quantity, 0)

    def test_rejected_and_canceled_without_fill_leave_balances_unchanged(self):
        for status in ("rejected", "canceled"):
            order = self.submit_pending()
            self.event(order, status, 0, None)
            self.assertEqual(float(self.portfolio.cash_balance), 10000)
            self.assertIsNone(self.db.scalar(select(Trade).where(Trade.order_id == order.id)))

    def test_duplicate_confirmation_and_changed_payload(self):
        payload = self.payload()
        with patch("app.services.trade_service.broker_service.submit_market_order", return_value=BrokerOrderResult(status="submitted", broker_order_id="one")) as submit:
            first = trade_service.create_order(self.db, self.user_id, payload)
            second = trade_service.create_order(self.db, self.user_id, payload)
            self.assertEqual(first.id, second.id)
            self.assertEqual(submit.call_count, 1)
            with self.assertRaisesRegex(ValueError, "different order"):
                trade_service.create_order(self.db, self.user_id, payload.model_copy(update={"quantity": 11}))

    def test_uncertain_submission_reconciles_by_client_id_without_retry(self):
        payload = self.payload()
        with patch("app.services.trade_service.broker_service.submit_market_order", return_value=BrokerOrderResult(status="unavailable")) as submit:
            order = trade_service.create_order(self.db, self.user_id, payload)
            trade_service.create_order(self.db, self.user_id, payload)
            self.assertEqual(submit.call_count, 1)
        self.assertEqual(order.status, "submitted")
        with patch("app.services.trade_service.broker_service.get_order_by_client_id", return_value=BrokerOrderResult(status="filled", broker_order_id="recovered", filled_quantity=10, filled_average_price=100)) as lookup:
            trade_service.synchronize_orders(self.db, self.user_id)
            lookup.assert_called_once_with(order.client_order_id)
        self.assertEqual(float(self.portfolio.cash_balance), 9000)
        self.assertEqual(order.status, "filled")

    def test_queued_confirmation_is_deduplicated_and_reserves_cash(self):
        with patch("app.services.market_schedule.market_schedule_service.is_market_open", return_value=False):
            payload = self.payload()
            first = trade_service.create_order(self.db, self.user_id, payload)
            second = trade_service.create_order(self.db, self.user_id, payload)
            self.assertIsInstance(first, QueuedTrade)
            self.assertEqual(first.id, second.id)
            with self.assertRaises(ValueError):
                trade_service.create_order(self.db, self.user_id, self.payload())

    def test_isolation_and_preflight_never_submit(self):
        with patch("app.services.trade_service.broker_service.submit_market_order") as submit:
            trade_service.create_order(self.db, self.user_id, self.payload(), execute=False)
            with self.assertRaisesRegex(ValueError, "not found"):
                trade_service.create_order(self.db, self.user_id + 100000, self.payload())
            submit.assert_not_called()

    def test_queue_revalidation_and_retry_after_submission(self):
        payload = self.payload()
        with patch("app.services.market_schedule.market_schedule_service.is_market_open", return_value=False):
            queued = trade_service.create_order(self.db, self.user_id, payload)
        execution = payload.model_copy(update={"idempotency_key": uuid4()})
        with patch("app.services.trade_service.broker_service.submit_market_order", return_value=BrokerOrderResult(status="submitted", broker_order_id="queue-once")) as submit:
            order = trade_service.create_order(self.db, self.user_id, execution, queued_id=queued.id)
            retry = trade_service.create_order(self.db, self.user_id, execution, queued_id=queued.id)
            self.assertEqual(order.id, retry.id)
            self.assertEqual(submit.call_count, 1)
            self.assertEqual(trade_service.create_order(self.db, self.user_id, payload).id, order.id)

    def test_mode_change_cannot_execute_old_demo_confirmation(self):
        with patch("app.services.market_schedule.market_schedule_service.is_market_open", return_value=False):
            queued = trade_service.create_order(self.db, self.user_id, self.payload())
        with patch("app.services.trade_service.broker_service.is_configured", return_value=True), patch("app.services.trade_service.broker_service.submit_market_order") as submit:
            with self.assertRaisesRegex(ValueError, "broker mode"):
                trade_service.create_order(self.db, self.user_id, self.payload(), queued_id=queued.id)
            submit.assert_not_called()

    def test_cleared_queue_cannot_alias_a_reused_sqlite_id(self):
        with patch("app.services.market_schedule.market_schedule_service.is_market_open", return_value=False):
            old = self.payload()
            trade_service.create_order(self.db, self.user_id, old)
            portfolio_service.clear_queued_trades(self.db, self.user_id, self.portfolio.id)
            trade_service.create_order(self.db, self.user_id, self.payload())
            with self.assertRaisesRegex(ValueError, "canceled"):
                trade_service.create_order(self.db, self.user_id, old)

    def test_missing_fill_price_does_not_invent_an_execution(self):
        with patch("app.services.trade_service.broker_service.submit_market_order", return_value=BrokerOrderResult(status="filled", broker_order_id="missing-price", filled_quantity=10)):
            order = trade_service.create_order(self.db, self.user_id, self.payload())
        self.assertEqual(order.status, "submitted")
        self.assertEqual(float(self.portfolio.cash_balance), 10000)
        self.assertEqual(order.accounted_quantity, 0)

    def test_paper_endpoint_allowlist(self):
        broker = AlpacaPaperBrokerService()
        for url in ("https://api.alpaca.markets", "https://paper-api.alpaca.markets.evil.example", "http://paper-api.alpaca.markets"):
            broker.base_url = url
            with self.assertRaises(RuntimeError):
                broker.submit_market_order(ticker="SPY", side="buy", quantity=1)

    def test_http_broker_rejection_timeout_and_partial_fill(self):
        broker = AlpacaPaperBrokerService()
        with patch.object(broker, "is_configured", return_value=True), patch("app.services.broker_service.httpx.post") as post:
            post.return_value = httpx.Response(422, json={"message": "insufficient buying power"})
            self.assertEqual(broker.submit_market_order(ticker="SPY", side="buy", quantity=1).status, "rejected")
            post.side_effect = httpx.ReadTimeout("simulated timeout")
            uncertain = broker.submit_market_order(ticker="SPY", side="buy", quantity=1)
            self.assertEqual(uncertain.status, "unavailable")
            self.assertFalse(uncertain.simulated)
            post.side_effect = None
            post.return_value = httpx.Response(200, json={"id": "partial", "status": "partially_filled", "filled_qty": "0.5", "filled_avg_price": "100"})
            result = broker.submit_market_order(ticker="SPY", side="buy", quantity=1, client_order_id="test-client")
            self.assertEqual((result.status, result.filled_quantity, result.filled_average_price), ("submitted", .5, 100))
            self.assertEqual(post.call_args.kwargs["json"]["client_order_id"], "test-client")

    def test_shared_paper_broker_is_restricted_to_configured_owner(self):
        with patch("app.services.trade_service.broker_service.is_configured", return_value=True), patch("app.core.config.settings.alpaca_owner_user_id", self.user_id + 1), patch("app.services.trade_service.broker_service.submit_market_order") as submit:
            with self.assertRaisesRegex(ValueError, "not authorized"):
                trade_service.create_order(self.db, self.user_id, self.payload())
            submit.assert_not_called()

    def test_benchmarks_never_fabricate_demo_performance(self):
        self.assertEqual(benchmark_service.refresh_for_portfolio(self.db, self.portfolio), [])

    def test_benchmark_aligned_basis_and_stale_refusal(self):
        quote = {"source": "alpaca", "price": 100, "as_of": datetime.now(timezone.utc).isoformat(), "stale": False}
        with patch("app.services.benchmark_service.broker_service.is_configured", return_value=True), patch("app.services.benchmark_service.broker_service.price_snapshot", return_value=quote):
            first = benchmark_service.refresh_for_portfolio(self.db, self.portfolio)[0]
            self.assertEqual(first.total_return_pct, 0)
            quote["price"] = 110
            second = benchmark_service.refresh_for_portfolio(self.db, self.portfolio)[0]
            self.assertAlmostEqual(second.total_return_pct, 10)
            self.assertEqual(second.provenance["portfolio_return_pct"], 0)
            quote["stale"] = True
            self.assertEqual(benchmark_service.refresh_for_portfolio(self.db, self.portfolio), [])

    def test_report_marks_fresh_quotes_and_compares_verified_days(self):
        self.portfolio.cash_balance = 9900
        self.db.add(Position(portfolio_id=self.portfolio.id, ticker="SPY", quantity=1,
                             average_cost=100, market_price=100, market_value=100))
        self.db.add(DailyReport(portfolio_id=self.portfolio.id, report_date=date.today() - timedelta(days=1),
                                summary={"market_valuation": {"value": 10000, "source": "alpaca"}}))
        self.db.commit()
        self.db.expire_all()
        quote = {"source": "alpaca", "price": 110, "as_of": datetime.now(timezone.utc).isoformat(), "stale": False}
        with patch("app.services.report_service.broker_service.is_configured", return_value=True), \
             patch("app.services.report_service.broker_service.price_snapshot", return_value=quote), \
             patch("app.services.report_service.benchmark_service.refresh_for_portfolio", return_value=[]):
            report = report_service.generate_daily_report(self.db, self.portfolio.id)
        self.assertEqual(report.summary["current_portfolio_value"], 10000)
        self.assertEqual(report.summary["market_valuation"]["value"], 10010)
        self.assertEqual(report.summary["market_valuation"]["source"], "alpaca")
        self.assertAlmostEqual(report.summary["daily_return_pct"], 0.1)

    def test_report_refuses_stale_quote_instead_of_fabricating_return(self):
        self.db.add(Position(portfolio_id=self.portfolio.id, ticker="SPY", quantity=1,
                             average_cost=100, market_price=100, market_value=100))
        self.db.commit()
        self.db.expire_all()
        quote = {"source": "alpaca", "price": 110, "as_of": datetime.now(timezone.utc).isoformat(), "stale": True}
        with patch("app.services.report_service.broker_service.is_configured", return_value=True), \
             patch("app.services.report_service.broker_service.price_snapshot", return_value=quote), \
             patch("app.services.report_service.benchmark_service.refresh_for_portfolio", return_value=[]):
            report = report_service.generate_daily_report(self.db, self.portfolio.id)
        self.assertIsNone(report.summary["market_valuation"]["value"])
        self.assertIsNone(report.summary["daily_return_pct"])
        self.assertIsNone(report.summary["market_total_return_pct"])
