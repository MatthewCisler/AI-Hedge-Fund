"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const items = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/portfolios", label: "Portfolios" },
  { href: "/settings", label: "Rules" },
  { href: "/trades", label: "Trades" },
  { href: "/ai", label: "AI Decisions" },
  { href: "/benchmarks", label: "Benchmarks" },
  { href: "/reports", label: "Reports" },
];

export function PrimaryNavigation() {
  const pathname = usePathname();
  return (
    <nav className="sideNav" aria-label="Primary navigation">
      {items.map((item) => {
        const active = pathname === item.href || (item.href === "/portfolios" && pathname.startsWith("/portfolios/"));
        return <Link key={item.href} href={item.href} className={`navLink${active ? " active" : ""}`} aria-current={active ? "page" : undefined}>{item.label}</Link>;
      })}
    </nav>
  );
}
