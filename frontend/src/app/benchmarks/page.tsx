import { AppLayout } from "@/components/layout";
import { SectionCard } from "@/components/cards";
import { ActionButton } from "@/components/action-button";
import { fetchDashboard } from "@/lib/api";
import { formatChicagoTimestamp } from "@/lib/format";

export default async function BenchmarksPage() {
  const dashboard = await fetchDashboard();
  return (
    <AppLayout>
      <div className="pageHeader"><div><p className="eyebrow">Benchmarks</p><h1>Observed portfolio comparison</h1></div></div>
      <p className="safetyNotice">Returns start at the first synchronized broker-price snapshot, not portfolio creation. Both sides use the same recorded observation period. Demo quotes and missing history never become market returns. Price return excludes dividends and fees.</p>
      {dashboard?.portfolios.length ? dashboard.portfolios.map(portfolio => {
        const benchmark = dashboard.benchmarks.find(item => item.portfolio_id === portfolio.id && item.benchmark_symbol === portfolio.benchmark_symbol && item.provenance);
        const evidence = benchmark?.provenance;
        return <SectionCard key={portfolio.id} title={portfolio.name} subtitle={`Selected benchmark: ${portfolio.benchmark_symbol}`}>
          <ActionButton label="Refresh comparison" path={`/portfolios/${portfolio.id}/benchmarks/refresh`} />
          {benchmark && evidence ? <>
            <p>Portfolio: {evidence.portfolio_return_pct.toFixed(2)}% · Benchmark: {benchmark.total_return_pct.toFixed(2)}% · Difference: {(evidence.portfolio_return_pct - benchmark.total_return_pct).toFixed(2)} percentage points</p>
            <p className="muted">{formatChicagoTimestamp(evidence.start_at)} → {formatChicagoTimestamp(evidence.end_at)} · Source: {evidence.source}</p>
            <p className="muted">Recorded observation, not a live valuation. A stale or unavailable refresh leaves this dated observation unchanged. Daily return unavailable.</p>
          </> : <p className="emptyState">No reliable comparison yet. Fresh broker quotes for the benchmark and every holding are required within the same one-minute observation window. Demo mode does not provide real benchmark performance.</p>}
        </SectionCard>;
      }) : <p className="emptyState">Create a portfolio to track its selected benchmark.</p>}
    </AppLayout>
  );
}
