"""Observed price-return comparisons; never invent missing historical returns."""

from datetime import date, datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.benchmark import BENCHMARK_SYMBOLS, BenchmarkSnapshot
from app.models.portfolio import Portfolio
from app.services.broker_service import broker_service


class BenchmarkService:
    symbols = BENCHMARK_SYMBOLS

    def refresh_for_portfolio(self, db: Session, portfolio: Portfolio, snapshot_date: date | None = None) -> list[BenchmarkSnapshot]:
        if not broker_service.is_configured():
            return []  # Demo quotes are not market performance.
        now = datetime.now(timezone.utc)
        if snapshot_date and snapshot_date != now.date():
            return []  # Cannot retrospectively value holdings with today's prices.
        symbol = portfolio.benchmark_symbol
        weights = {"SPY": .6, "BND": .4} if symbol == "60_40" else {symbol: 1.0}
        tickers = set(weights) | {p.ticker for p in portfolio.positions if p.quantity}
        quotes = {ticker: broker_service.price_snapshot(ticker) for ticker in tickers}
        if any(q["source"] != "alpaca" or q["stale"] or not q["price"] or not q["as_of"] for q in quotes.values()):
            return []
        timestamps = [datetime.fromisoformat(q["as_of"]) for q in quotes.values()]
        if any(t.date() != now.date() for t in timestamps) or (max(timestamps) - min(timestamps)).total_seconds() > 60:
            return []
        portfolio_value = float(portfolio.cash_balance) + sum(p.quantity * quotes[p.ticker]["price"] for p in portfolio.positions if p.quantity)
        baseline = db.scalar(select(BenchmarkSnapshot).where(
            BenchmarkSnapshot.portfolio_id == portfolio.id, BenchmarkSnapshot.benchmark_symbol == symbol,
            BenchmarkSnapshot.provenance.is_not(None)).order_by(BenchmarkSnapshot.snapshot_date).limit(1))
        basis = baseline.provenance if baseline else {
            "start_at": min(timestamps).isoformat(), "baseline_prices": {t: quotes[t]["price"] for t in weights},
            "portfolio_baseline_value": portfolio_value,
        }
        growth = sum(weight * quotes[ticker]["price"] / basis["baseline_prices"][ticker] for ticker, weight in weights.items())
        snapshot = db.scalar(select(BenchmarkSnapshot).where(BenchmarkSnapshot.portfolio_id == portfolio.id,
            BenchmarkSnapshot.benchmark_symbol == symbol, BenchmarkSnapshot.snapshot_date == now.date()))
        if not snapshot:
            snapshot = BenchmarkSnapshot(portfolio_id=portfolio.id, benchmark_symbol=symbol, snapshot_date=now.date())
            db.add(snapshot)
        snapshot.initial_value = basis["portfolio_baseline_value"]
        snapshot.current_value = snapshot.initial_value * growth
        snapshot.total_return_pct = (growth - 1) * 100
        snapshot.daily_return_pct = 0  # Legacy schema; daily_return_available explicitly false.
        snapshot.provenance = {**basis, "source": "alpaca", "end_at": max(timestamps).isoformat(),
            "quotes": quotes, "daily_return_available": False,
            "portfolio_return_pct": (portfolio_value / basis["portfolio_baseline_value"] - 1) * 100,
            "method": "Observed price return from first synchronized snapshot; no dividends, fees or fabricated history."}
        db.commit()
        db.refresh(snapshot)
        return [snapshot]

    def list_for_portfolio(self, db: Session, portfolio_id: int) -> list[BenchmarkSnapshot]:
        return list(db.scalars(select(BenchmarkSnapshot).where(BenchmarkSnapshot.portfolio_id == portfolio_id,
            BenchmarkSnapshot.provenance.is_not(None)).order_by(BenchmarkSnapshot.snapshot_date.desc())).all())

    def latest_for_portfolio(self, db: Session, portfolio_id: int) -> list[BenchmarkSnapshot]:
        rows = self.list_for_portfolio(db, portfolio_id)
        return [row for row in rows if row.snapshot_date == rows[0].snapshot_date] if rows else []


benchmark_service = BenchmarkService()
