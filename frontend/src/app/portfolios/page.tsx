import Link from "next/link";
import { AppLayout } from "@/components/layout";
import { SectionCard } from "@/components/cards";
import { CreatePortfolioForm } from "@/components/portfolio-forms";
import { fetchDashboard } from "@/lib/api";

function money(value = 0) {
  return `$${Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}

function pct(value = 0) {
  return `${Number(value).toFixed(2)}%`;
}

export default async function PortfoliosPage() {
  const dashboard = await fetchDashboard();
  const portfolios = dashboard?.portfolios ?? [];

  return (
    <AppLayout>
      <div className="pageHeader">
        <div>
          <p className="eyebrow">Portfolio hub</p>
          <h1>Your paper portfolios</h1>
          <p className="muted">Create, compare, and manage portfolios without risking real capital.</p>
        </div>
        <a className="button primary" href="#create-portfolio">Create portfolio</a>
      </div>

      <div className="pageStack">
        {!dashboard ? <div className="warningBanner" role="alert"><strong>Portfolio data could not be loaded.</strong><span>Check that the backend is running, then refresh this page. You can keep entered wizard values if a creation request fails.</span></div> : null}
        <SectionCard title="All portfolios" subtitle={`${portfolios.length} paper ${portfolios.length === 1 ? "portfolio" : "portfolios"}`}>
          {portfolios.length ? (
            <div className="portfolioGrid">
              {portfolios.map((portfolio) => {
                const benchmark = dashboard?.benchmarks.find(
                  (item) => item.portfolio_id === portfolio.id && item.benchmark_symbol === portfolio.benchmark_symbol,
                );
                return (
                  <Link key={portfolio.id} href={`/portfolios/${portfolio.id}`} className="portfolioCard">
                    <div className="cardTopline">
                      <strong>{portfolio.name}</strong>
                      <span className={portfolio.is_active ? "statusPill active" : "statusPill"}>{portfolio.is_active ? "Active" : "Paused"}</span>
                    </div>
                    <p className="muted">{portfolio.risk_profile} risk</p>
                    <div className="metricGrid compact">
                      <div>
                        <span>Cash</span>
                        <strong>{money(portfolio.cash_balance)}</strong>
                      </div>
                      <div>
                        <span>Book value</span>
                        <strong>{money(portfolio.current_value)}</strong>
                      </div>
                      <div>
                        <span>Daily</span>
                        <strong className={(portfolio.daily_gain_loss ?? 0) > 0 ? "positiveText" : (portfolio.daily_gain_loss ?? 0) < 0 ? "negativeText" : ""}>{portfolio.daily_gain_loss == null ? "Unavailable" : money(portfolio.daily_gain_loss)}</strong>
                      </div>
                      <div>
                        <span>Book return</span>
                        <strong className={portfolio.total_return_pct > 0 ? "positiveText" : portfolio.total_return_pct < 0 ? "negativeText" : ""}>{pct(portfolio.total_return_pct)}</strong>
                      </div>
                    </div>
                    <p className="muted">
                      Benchmark {portfolio.benchmark_symbol === "60_40" ? "60/40" : portfolio.benchmark_symbol}:{" "}
                      {benchmark ? `${pct((benchmark.provenance?.portfolio_return_pct ?? 0) - benchmark.total_return_pct)} vs benchmark` : "not available yet"}
                    </p>
                    <span className="cardAction">Open portfolio <span aria-hidden="true">→</span></span>
                  </Link>
                );
              })}
            </div>
          ) : (
            <div className="emptyState roomy"><strong>No portfolios yet</strong><p>Build your first simulated portfolio in three short steps. It will begin entirely in cash, with no orders or holdings.</p><a className="button primary" href="#create-portfolio">Create your first portfolio</a></div>
          )}
        </SectionCard>

        <div id="create-portfolio" className="anchorTarget"><SectionCard title="Create a portfolio" subtitle="Three steps · no money invested during setup"><CreatePortfolioForm /></SectionCard></div>
      </div>
    </AppLayout>
  );
}
