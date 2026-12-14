import { expect, test } from "@playwright/test";

for (const width of [1440, 390]) {
  test(`registration, onboarding, rules, logout at ${width}px`, async ({ page, context }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/portfolios");
    await expect(page).toHaveURL(/\/login/);
    await page.goto("/register");
    const email = `qa-${width}-${Date.now()}@example.com`;
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.getByLabel("Password", { exact: true }).fill("browser-test-password");
    const sessionResponse = page.waitForResponse(r => r.url().endsWith("/api/session"));
    await page.getByRole("button", { name: "Register", exact: true }).click();
    expect(await (await sessionResponse).json()).toEqual({ status: "authenticated" });
    await expect(page).toHaveURL(/\/portfolios$/);
    expect((await context.cookies()).find(c => c.name === "paper_fund_session")?.httpOnly).toBe(true);
    expect(await page.evaluate(() => document.cookie)).not.toContain("paper_fund_session");
    await expect(page.getByText("No portfolios yet", { exact: true })).toBeVisible();
    const wizard = page.locator("form.wizard");
    let creates = 0;
    page.on("request", r => { if (r.method() === "POST" && r.url().endsWith("/api/backend/portfolios")) creates++; });
    await wizard.getByRole("button", { name: "Continue" }).click();
    await expect(wizard.getByText("Portfolio basics", { exact: true })).toBeVisible();
    await wizard.getByLabel("Portfolio name", { exact: false }).fill("All cash QA");
    await wizard.getByLabel("Initial paper investment", { exact: false }).fill("25000.50");
    await wizard.getByLabel("Portfolio name", { exact: false }).press("Enter");
    // Enter may advance, but must never create a portfolio.
    expect(creates).toBe(0);
    if (await wizard.getByText("Portfolio basics", { exact: true }).isVisible())
      await wizard.getByRole("button", { name: "Continue" }).click();
    await wizard.getByRole("button", { name: "Back", exact: true }).click();
    await expect(wizard.getByLabel("Portfolio name", { exact: false })).toHaveValue("All cash QA");
    await expect(wizard.getByLabel("Initial paper investment", { exact: false })).toHaveValue("25000.5");
    await wizard.getByRole("button", { name: "Continue" }).click();
    await wizard.getByRole("button", { name: "Continue" }).click();
    await wizard.getByLabel("Allowed tickers", { exact: false }).pressSequentially("spy, msft, SPY");
    await wizard.getByLabel("Blocked tickers", { exact: false }).fill("spy");
    await wizard.getByRole("button", { name: "Create portfolio", exact: true }).click();
    await expect(wizard.getByRole("alert")).toContainText("both allowed and blocked");
    expect(creates).toBe(0);
    await wizard.getByLabel("Blocked tickers", { exact: false }).fill("GME");
    await page.screenshot({ path: `test-results/wizard-${width}.png`, fullPage: true });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    // A correctable backend error must retain input and permit retry.
    await page.route("**/api/backend/portfolios", async route => {
      if (route.request().method() === "POST") {
        await route.fulfill({ status: 422, contentType: "application/json", body: JSON.stringify({ detail: [{ msg: "Please review the portfolio settings." }] }) });
      } else await route.continue();
    });
    await wizard.getByRole("button", { name: "Create portfolio", exact: true }).click();
    await expect(wizard.getByRole("alert")).toContainText("review the portfolio settings");
    await expect(wizard.getByLabel("Allowed tickers", { exact: false })).toHaveValue("spy, msft, SPY");
    await page.unroute("**/api/backend/portfolios");
    const created = page.waitForResponse(r => r.url().endsWith("/api/backend/portfolios") && r.request().method() === "POST");
    await wizard.getByRole("button", { name: "Create portfolio", exact: true }).click();
    const portfolio = await (await created).json();
    await expect(page).toHaveURL(new RegExp(`/portfolios/${portfolio.id}$`));
    expect(portfolio.cash_balance).toBe(25000.5);
    expect(portfolio.current_value).toBe(25000.5);
    expect(portfolio.rules.allowed_tickers).toEqual(["SPY", "MSFT"]);
    for (const key of ["positions", "queued_trades", "trades", "ai_decisions"]) expect(portfolio[key]).toEqual([]);
    await expect(page.getByText("This portfolio is entirely in cash")).toBeVisible();
    await page.goto(`/portfolios/${portfolio.id}/settings`);
    await page.getByLabel("Cash reserve %", { exact: true }).fill("9.5");
    await page.getByRole("button", { name: "Save rules", exact: true }).click();
    await expect(page.getByRole("status")).toContainText("Rules saved successfully");
    await page.getByRole("button", { name: "Log out", exact: true }).click();
    await expect(page).toHaveURL(/\/login/);
    expect((await page.request.get("/api/backend/portfolios")).status()).toBe(401);
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.getByLabel("Password", { exact: true }).fill("browser-test-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page).toHaveURL(/\/portfolios$/);
  });
}
