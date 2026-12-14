"use client";

import { FormEvent, useState, useRef } from "react";
import { useRouter } from "next/navigation";
import { PortfolioDetail, PortfolioRule, RiskProfile } from "@/lib/types";
import { clientApi } from "@/lib/client-api";

const riskProfiles: Array<{
  value: RiskProfile;
  label: string;
  description: string;
}> = [
  {
    value: "safe",
    label: "Conservative",
    description: "Smaller positions, more cash, and fewer trades.",
  },
  {
    value: "balanced",
    label: "Balanced",
    description: "Moderate limits designed for a measured paper strategy.",
  },
  {
    value: "risky",
    label: "Aggressive",
    description: "Larger positions and more activity within hard safeguards.",
  },
  {
    value: "custom",
    label: "Custom",
    description: "A neutral starting point you can tune rule by rule.",
  },
];
const benchmarks = ["SPY", "QQQ", "DIA", "60_40"];

type RuleValues = Omit<PortfolioRule, "portfolio_id">;
type WizardValues = {
  name: string;
  initial_investment: number;
  risk_profile: RiskProfile;
  benchmark_symbol: string;
  rules: RuleValues;
};

const defaults: Record<RiskProfile, RuleValues> = {
  safe: {
    max_position_size_pct: 8,
    max_daily_trades: 2,
    max_weekly_trades: 8,
    etf_allowed: true,
    rebalance_threshold: 4,
    sector_concentration_limit: 20,
    cash_reserve_pct: 12,
    minimum_liquidity_volume: 1000000,
    allow_queued_after_hours: true,
    cooldown_minutes_per_ticker: 120,
    allowed_tickers: [],
    blocked_tickers: [],
    aggressiveness: 25,
    after_hours_news_scanning: true,
  },
  balanced: {
    max_position_size_pct: 12,
    max_daily_trades: 4,
    max_weekly_trades: 15,
    etf_allowed: true,
    rebalance_threshold: 5,
    sector_concentration_limit: 25,
    cash_reserve_pct: 7.5,
    minimum_liquidity_volume: 750000,
    allow_queued_after_hours: true,
    cooldown_minutes_per_ticker: 90,
    allowed_tickers: [],
    blocked_tickers: [],
    aggressiveness: 50,
    after_hours_news_scanning: true,
  },
  risky: {
    max_position_size_pct: 18,
    max_daily_trades: 6,
    max_weekly_trades: 25,
    etf_allowed: true,
    rebalance_threshold: 7.5,
    sector_concentration_limit: 35,
    cash_reserve_pct: 3,
    minimum_liquidity_volume: 300000,
    allow_queued_after_hours: true,
    cooldown_minutes_per_ticker: 45,
    allowed_tickers: [],
    blocked_tickers: [],
    aggressiveness: 75,
    after_hours_news_scanning: true,
  },
  custom: {
    max_position_size_pct: 10,
    max_daily_trades: 3,
    max_weekly_trades: 15,
    etf_allowed: true,
    rebalance_threshold: 5,
    sector_concentration_limit: 25,
    cash_reserve_pct: 5,
    minimum_liquidity_volume: 500000,
    allow_queued_after_hours: true,
    cooldown_minutes_per_ticker: 60,
    allowed_tickers: [],
    blocked_tickers: [],
    aggressiveness: 50,
    after_hours_news_scanning: true,
  },
};

function tickerList(value: string) {
  return [
    ...new Set(
      value
        .split(/[,\s]+/)
        .map((item) => item.trim().toUpperCase())
        .filter(Boolean),
    ),
  ];
}

function money(value: number) {
  return `$${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}
function benchmarkLabel(value: string) {
  return value === "60_40" ? "60/40 portfolio" : value;
}

function Field({
  label,
  description,
  children,
}: {
  label: string;
  description?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      {description ? <small>{description}</small> : null}
      {children}
    </label>
  );
}

function Switch({
  name,
  label,
  description,
  checked,
  onChange,
}: {
  name?: string;
  label: string;
  description?: string;
  checked: boolean;
  onChange?: (checked: boolean) => void;
}) {
  const control = onChange
    ? {
        checked,
        onChange: (event: React.ChangeEvent<HTMLInputElement>) =>
          onChange(event.target.checked),
      }
    : { defaultChecked: checked };
  return (
    <label className="switchField">
      <input name={name} type="checkbox" {...control} />
      <span className="switchTrack" aria-hidden="true" />
      <span>
        <strong>{label}</strong>
        {description ? <small>{description}</small> : null}
      </span>
    </label>
  );
}

export function CreatePortfolioForm() {
  const router = useRouter();
  const submitting = useRef(false);
  const [allowedText, setAllowedText] = useState("");
  const [blockedText, setBlockedText] = useState("");
  const [step, setStep] = useState(1);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [values, setValues] = useState<WizardValues>({
    name: "",
    initial_investment: 100000,
    risk_profile: "balanced",
    benchmark_symbol: "SPY",
    rules: { ...defaults.balanced },
  });

  function update<K extends keyof WizardValues>(
    key: K,
    value: WizardValues[K],
  ) {
    setValues((current) => ({ ...current, [key]: value }));
    setMessage("");
  }
  function updateRule<K extends keyof RuleValues>(
    key: K,
    value: RuleValues[K],
  ) {
    setValues((current) => ({
      ...current,
      rules: { ...current.rules, [key]: value },
    }));
    setMessage("");
  }
  function validate(currentStep: number) {
    if (currentStep === 1 && !values.name.trim())
      return "Enter a portfolio name to continue.";
    if (
      currentStep === 1 &&
      (!Number.isFinite(values.initial_investment) ||
        values.initial_investment <= 0)
    )
      return "Initial paper investment must be greater than zero.";
    const overlap = values.rules.allowed_tickers.filter((ticker) =>
      values.rules.blocked_tickers.includes(ticker),
    );
    if (currentStep === 3 && overlap.length)
      return `${overlap.join(", ")} cannot be both allowed and blocked.`;
    return "";
  }
  function next() {
    const form = document.querySelector<HTMLFormElement>("form.wizard");
    if (form && !form.reportValidity()) return;
    const error = validate(step);
    if (error) return setMessage(error);
    setMessage("");
    setStep((current) => Math.min(3, current + 1));
  }
  function selectRisk(profile: RiskProfile) {
    setValues((current) => ({
      ...current,
      risk_profile: profile,
      rules: {
        ...defaults[profile],
        allowed_tickers: current.rules.allowed_tickers,
        blocked_tickers: current.rules.blocked_tickers,
      },
    }));
    setMessage("");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (step < 3) {
      next();
      return;
    }
    const error = validate(1) || validate(3);
    if (error) return setMessage(error);
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setMessage("");
    const result = await clientApi<PortfolioDetail>("/portfolios", {
      method: "POST",
      body: JSON.stringify({ ...values, name: values.name.trim() }),
    });
    if (!result.ok) {
      setMessage(result.error);
      setBusy(false);
      submitting.current = false;
      return;
    }
    router.push(`/portfolios/${result.data.id}`);
    router.refresh();
  }

  return (
    <form
      className="wizard"
      onSubmit={submit}
      aria-describedby={message ? "wizard-message" : undefined}
    >
      <ol className="stepper" aria-label="Portfolio creation progress">
        {["Basics", "Strategy", "Rules & review"].map((label, index) => (
          <li
            key={label}
            className={
              step === index + 1
                ? "current"
                : step > index + 1
                  ? "complete"
                  : ""
            }
            aria-current={step === index + 1 ? "step" : undefined}
          >
            <span>{step > index + 1 ? "✓" : index + 1}</span>
            {label}
          </li>
        ))}
      </ol>

      {step === 1 ? (
        <fieldset className="wizardPanel">
          <legend>Portfolio basics</legend>
          <p className="muted">
            Start with a name and a paper-money balance. Nothing is invested
            during setup.
          </p>
          <div className="formGrid">
            <Field
              label="Portfolio name"
              description="A recognizable name you can change later."
            >
              <input
                autoFocus
                value={values.name}
                onChange={(event) => update("name", event.target.value)}
                maxLength={120}
                placeholder="Long-term core"
                required
              />
            </Field>
            <Field
              label="Initial paper investment"
              description="Your portfolio begins with this entire amount in cash."
            >
              <input
                type="number"
                min="1"
                max="1000000000"
                step="0.01"
                value={values.initial_investment}
                onChange={(event) =>
                  update("initial_investment", Number(event.target.value))
                }
                required
              />
            </Field>
          </div>
          <div className="cashNotice">
            <strong>100% cash at creation</strong>
            <span>
              {money(values.initial_investment || 0)} cash · $0 invested · no
              orders
            </span>
          </div>
        </fieldset>
      ) : null}

      {step === 2 ? (
        <fieldset className="wizardPanel">
          <legend>Strategy and risk</legend>
          <p className="muted">
            These choices set starting guardrails. You can edit every rule
            later.
          </p>
          <div className="formGrid">
            <Field
              label="Risk profile"
              description={
                riskProfiles.find(
                  (profile) => profile.value === values.risk_profile,
                )?.description
              }
            >
              <select
                value={values.risk_profile}
                onChange={(event) =>
                  selectRisk(event.target.value as RiskProfile)
                }
              >
                {riskProfiles.map((profile) => (
                  <option key={profile.value} value={profile.value}>
                    {profile.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field
              label="Benchmark"
              description="Used only to compare performance."
            >
              <select
                value={values.benchmark_symbol}
                onChange={(event) =>
                  update("benchmark_symbol", event.target.value)
                }
              >
                {benchmarks.map((benchmark) => (
                  <option key={benchmark} value={benchmark}>
                    {benchmarkLabel(benchmark)}
                  </option>
                ))}
              </select>
            </Field>
            <Field
              label="Trading aggressiveness"
              description="Influences idea ranking; hard rules still take priority."
            >
              <select
                value={values.rules.aggressiveness}
                onChange={(event) =>
                  updateRule("aggressiveness", Number(event.target.value))
                }
              >
                <option value="25">Cautious</option>
                <option value="50">Measured</option>
                <option value="75">Assertive</option>
              </select>
            </Field>
          </div>
        </fieldset>
      ) : null}

      {step === 3 ? (
        <fieldset className="wizardPanel">
          <legend>Rules and review</legend>
          <p className="muted">
            AI may propose ideas, but these deterministic controls decide
            whether an order can proceed.
          </p>
          <div className="formGrid rulesGrid">
            <Field
              label="Maximum position"
              description="Largest share of the portfolio for one holding."
            >
              <input
                type="number"
                min="1"
                max="100"
                value={values.rules.max_position_size_pct}
                onChange={(event) =>
                  updateRule(
                    "max_position_size_pct",
                    Number(event.target.value),
                  )
                }
              />
            </Field>
            <Field
              label="Cash reserve"
              description="Minimum percentage kept uninvested."
            >
              <input
                type="number"
                min="0"
                max="100"
                step="any"
                value={values.rules.cash_reserve_pct}
                onChange={(event) =>
                  updateRule("cash_reserve_pct", Number(event.target.value))
                }
              />
            </Field>
            <Field label="Daily trade limit">
              <input
                type="number"
                min="0"
                max="100"
                value={values.rules.max_daily_trades}
                onChange={(event) =>
                  updateRule("max_daily_trades", Number(event.target.value))
                }
              />
            </Field>
            <Field label="Weekly trade limit">
              <input
                type="number"
                min="0"
                max="500"
                value={values.rules.max_weekly_trades}
                onChange={(event) =>
                  updateRule("max_weekly_trades", Number(event.target.value))
                }
              />
            </Field>
            <Field label="Sector concentration limit">
              <input
                type="number"
                min="1"
                max="100"
                value={values.rules.sector_concentration_limit}
                onChange={(event) =>
                  updateRule(
                    "sector_concentration_limit",
                    Number(event.target.value),
                  )
                }
              />
            </Field>
            <Field label="Rebalance threshold">
              <input
                type="number"
                min="0"
                max="100"
                step="0.5"
                value={values.rules.rebalance_threshold}
                onChange={(event) =>
                  updateRule("rebalance_threshold", Number(event.target.value))
                }
              />
            </Field>
            <Field label="Ticker cooldown (minutes)">
              <input
                type="number"
                min="0"
                value={values.rules.cooldown_minutes_per_ticker}
                onChange={(event) =>
                  updateRule(
                    "cooldown_minutes_per_ticker",
                    Number(event.target.value),
                  )
                }
              />
            </Field>
            <Field label="Minimum daily volume">
              <input
                type="number"
                min="0"
                step="10000"
                value={values.rules.minimum_liquidity_volume}
                onChange={(event) =>
                  updateRule(
                    "minimum_liquidity_volume",
                    Number(event.target.value),
                  )
                }
              />
            </Field>
            <Field
              label="Allowed tickers"
              description="Optional. Leave blank to allow any otherwise eligible symbol."
            >
              <input
                value={allowedText}
                onChange={(event) => {
                  setAllowedText(event.target.value);
                  updateRule("allowed_tickers", tickerList(event.target.value));
                }}
                placeholder="AAPL, MSFT, SPY"
              />
            </Field>
            <Field
              label="Blocked tickers"
              description="Symbols the rules engine must reject."
            >
              <input
                value={blockedText}
                onChange={(event) => {
                  setBlockedText(event.target.value);
                  updateRule("blocked_tickers", tickerList(event.target.value));
                }}
                placeholder="GME"
              />
            </Field>
          </div>
          <div className="toggleGrid">
            <Switch
              label="Allow ETFs"
              description="Permit exchange-traded funds."
              checked={values.rules.etf_allowed}
              onChange={(checked) => updateRule("etf_allowed", checked)}
            />
            <Switch
              label="Queue after hours"
              description="Hold approved orders for the next market open."
              checked={values.rules.allow_queued_after_hours}
              onChange={(checked) =>
                updateRule("allow_queued_after_hours", checked)
              }
            />
            <Switch
              label="After-hours news scanning"
              description="Include scheduled news research outside market hours."
              checked={values.rules.after_hours_news_scanning}
              onChange={(checked) =>
                updateRule("after_hours_news_scanning", checked)
              }
            />
          </div>
          <div className="reviewPanel">
            <h3>Review</h3>
            <dl>
              <div>
                <dt>Name</dt>
                <dd>{values.name}</dd>
              </div>
              <div>
                <dt>Starting cash</dt>
                <dd>{money(values.initial_investment)}</dd>
              </div>
              <div>
                <dt>Risk</dt>
                <dd>
                  {
                    riskProfiles.find(
                      (profile) => profile.value === values.risk_profile,
                    )?.label
                  }
                </dd>
              </div>
              <div>
                <dt>Benchmark</dt>
                <dd>{benchmarkLabel(values.benchmark_symbol)}</dd>
              </div>
              <div>
                <dt>Position / cash limits</dt>
                <dd>
                  {values.rules.max_position_size_pct}% max ·{" "}
                  {values.rules.cash_reserve_pct}% reserve
                </dd>
              </div>
              <div>
                <dt>Trade limits</dt>
                <dd>
                  {values.rules.max_daily_trades} daily ·{" "}
                  {values.rules.max_weekly_trades} weekly
                </dd>
              </div>
            </dl>
            <p className="safetyLine">
              <strong>
                Advisory AI, deterministic rules, your confirmation.
              </strong>{" "}
              Creating this portfolio will not run analysis or create a trade.
            </p>
          </div>
        </fieldset>
      ) : null}

      {message ? (
        <p id="wizard-message" className="formMessage error" role="alert">
          {message}
        </p>
      ) : null}
      <div className="wizardActions">
        {step > 1 ? (
          <button
            className="button secondary"
            type="button"
            onClick={() => {
              setStep((current) => current - 1);
              setMessage("");
            }}
            disabled={busy}
          >
            Back
          </button>
        ) : (
          <span />
        )}
        {step < 3 ? (
          <button key="continue" className="button primary" type="button" onClick={next}>
            Continue
          </button>
        ) : (
          <button key="create" className="button primary" type="submit" disabled={busy}>
            {busy ? "Creating portfolio…" : "Create portfolio"}
          </button>
        )}
      </div>
    </form>
  );
}

export function PortfolioSettingsForm({
  portfolio,
}: {
  portfolio: PortfolioDetail;
}) {
  const router = useRouter();
  const rules = portfolio.rules;
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [success, setSuccess] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setMessage("");
    setSuccess(false);
    const data = new FormData(event.currentTarget);
    const ruleBody = {
      max_position_size_pct: Number(data.get("max_position_size_pct")),
      max_daily_trades: Number(data.get("max_daily_trades")),
      max_weekly_trades: Number(data.get("max_weekly_trades")),
      etf_allowed: data.get("etf_allowed") === "on",
      rebalance_threshold: Number(data.get("rebalance_threshold")),
      sector_concentration_limit: Number(
        data.get("sector_concentration_limit"),
      ),
      cash_reserve_pct: Number(data.get("cash_reserve_pct")),
      minimum_liquidity_volume: Number(data.get("minimum_liquidity_volume")),
      allow_queued_after_hours: data.get("allow_queued_after_hours") === "on",
      cooldown_minutes_per_ticker: Number(
        data.get("cooldown_minutes_per_ticker"),
      ),
      allowed_tickers: tickerList(String(data.get("allowed_tickers") ?? "")),
      blocked_tickers: tickerList(String(data.get("blocked_tickers") ?? "")),
      aggressiveness: Number(data.get("aggressiveness")),
      after_hours_news_scanning: data.get("after_hours_news_scanning") === "on",
    };
    const portfolioResult = await clientApi<PortfolioDetail>(
      `/portfolios/${portfolio.id}`,
      {
        method: "PATCH",
        body: JSON.stringify({
          risk_profile: data.get("risk_profile"),
          is_active: data.get("is_active") === "on",
          benchmark_symbol: data.get("benchmark_symbol"),
        }),
      },
    );
    if (!portfolioResult.ok) {
      setMessage(portfolioResult.error);
      setBusy(false);
      return;
    }
    const ruleResult = await clientApi<PortfolioRule>(
      `/portfolios/${portfolio.id}/rules`,
      { method: "PATCH", body: JSON.stringify(ruleBody) },
    );
    if (!ruleResult.ok) {
      setMessage(ruleResult.error);
      setBusy(false);
      return;
    }
    setSuccess(true);
    setMessage("Rules saved successfully.");
    setBusy(false);
    router.refresh();
  }
  return (
    <form
      className="settingsForm"
      onSubmit={submit}
      aria-describedby={message ? "settings-message" : undefined}
    >
      <div className="formGrid">
        <Field label="Risk profile">
          <select name="risk_profile" defaultValue={portfolio.risk_profile}>
            {riskProfiles.map((profile) => (
              <option key={profile.value} value={profile.value}>
                {profile.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Benchmark">
          <select
            name="benchmark_symbol"
            defaultValue={portfolio.benchmark_symbol}
          >
            {benchmarks.map((benchmark) => (
              <option key={benchmark} value={benchmark}>
                {benchmarkLabel(benchmark)}
              </option>
            ))}
          </select>
        </Field>
        <Field
          label="Maximum position %"
          description="Maximum portfolio share for one holding."
        >
          <input
            name="max_position_size_pct"
            type="number"
            min="1"
            max="100"
            defaultValue={rules?.max_position_size_pct ?? 10}
          />
        </Field>
        <Field label="Sector concentration %">
          <input
            name="sector_concentration_limit"
            type="number"
            min="1"
            max="100"
            defaultValue={rules?.sector_concentration_limit ?? 25}
          />
        </Field>
        <Field label="Daily trade limit">
          <input
            name="max_daily_trades"
            type="number"
            min="0"
            max="100"
            defaultValue={rules?.max_daily_trades ?? 3}
          />
        </Field>
        <Field label="Weekly trade limit">
          <input
            name="max_weekly_trades"
            type="number"
            min="0"
            max="500"
            defaultValue={rules?.max_weekly_trades ?? 15}
          />
        </Field>
        <Field label="Cash reserve %">
          <input
            name="cash_reserve_pct"
            type="number"
            min="0"
            max="100"
            step="any"
            defaultValue={rules?.cash_reserve_pct ?? 5}
          />
        </Field>
        <Field label="Rebalance threshold %">
          <input
            name="rebalance_threshold"
            type="number"
            min="0"
            max="100"
            step="0.5"
            defaultValue={rules?.rebalance_threshold ?? 5}
          />
        </Field>
        <Field label="Ticker cooldown (minutes)">
          <input
            name="cooldown_minutes_per_ticker"
            type="number"
            min="0"
            defaultValue={rules?.cooldown_minutes_per_ticker ?? 60}
          />
        </Field>
        <Field label="Minimum daily volume">
          <input
            name="minimum_liquidity_volume"
            type="number"
            min="0"
            defaultValue={rules?.minimum_liquidity_volume ?? 500000}
          />
        </Field>
        <Field label="Aggressiveness">
          <select
            name="aggressiveness"
            defaultValue={rules?.aggressiveness ?? 50}
          >
            {rules && ![25, 50, 75].includes(rules.aggressiveness) ? (
              <option value={rules.aggressiveness}>
                Custom ({rules.aggressiveness})
              </option>
            ) : null}
            <option value="25">Cautious</option>
            <option value="50">Measured</option>
            <option value="75">Assertive</option>
          </select>
        </Field>
        <Field
          label="Allowed tickers"
          description="Comma-separated; blank allows all eligible symbols."
        >
          <input
            name="allowed_tickers"
            defaultValue={(rules?.allowed_tickers ?? []).join(", ")}
            placeholder="AAPL, MSFT, SPY"
          />
        </Field>
        <Field label="Blocked tickers">
          <input
            name="blocked_tickers"
            defaultValue={(rules?.blocked_tickers ?? []).join(", ")}
            placeholder="GME"
          />
        </Field>
      </div>
      <div className="toggleGrid">
        <Switch
          name="etf_allowed"
          label="Allow ETFs"
          checked={rules?.etf_allowed ?? true}
        />
        <Switch
          name="after_hours_news_scanning"
          label="After-hours news scanning"
          checked={rules?.after_hours_news_scanning ?? true}
        />
        <Switch
          name="allow_queued_after_hours"
          label="Queue after-hours orders"
          checked={rules?.allow_queued_after_hours ?? true}
        />
        <Switch
          name="is_active"
          label="Portfolio active"
          checked={portfolio.is_active}
        />
      </div>
      <div className="formFooter">
        <button key="create" className="button primary" type="submit" disabled={busy}>
          {busy ? "Saving changes…" : "Save rules"}
        </button>
        {message ? (
          <p
            id="settings-message"
            className={`formMessage ${success ? "success" : "error"}`}
            role={success ? "status" : "alert"}
          >
            {message}
          </p>
        ) : null}
      </div>
    </form>
  );
}
