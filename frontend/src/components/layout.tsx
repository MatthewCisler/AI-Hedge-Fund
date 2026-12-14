import { redirect } from "next/navigation";
import { ReactNode } from "react";
import { fetchSession } from "@/lib/api";
import { LogoutButton } from "@/components/logout-button";
import { PrimaryNavigation } from "@/components/navigation";

type LayoutProps = {
  children: ReactNode;
};

export async function AppLayout({ children }: LayoutProps) {
  const session = await fetchSession();
  if (!session) redirect("/login");
  return (
    <div className="shell">
      <aside className="sidebar">
        <div>
          <p className="eyebrow">Educational Simulation</p>
          <h1>Paper Hedge Fund</h1>
          <p className="muted">
            Multi-user paper portfolios with local AI research and deterministic controls.
          </p>
        </div>
        <PrimaryNavigation />
        <div className="sessionPanel">
          <span className={`modePill ${session?.broker_mode === "alpaca-paper" ? "paper" : "demo"}`}>
            {session?.broker_mode === "alpaca-paper" ? "Alpaca paper" : "Demo simulation"}
          </span>
          <small>{session?.full_name || session?.email || "Authenticated user"}</small>
          <LogoutButton />
        </div>
      </aside>
      <main className="content">{children}</main>
    </div>
  );
}
