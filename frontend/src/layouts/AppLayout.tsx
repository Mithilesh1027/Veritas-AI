import { NavLink, Outlet } from "react-router-dom";
import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { DataModeBadge } from "../components/DataModeBadge";

const nav = [
  ["/", "Home"], ["/analyze", "Analyze"], ["/claims", "Saved claims"], ["/report", "Report"], ["/evidence", "Evidence"],
  ["/graph", "Evidence graph"], ["/sources", "Source intelligence"], ["/history", "Claim history"],
  ["/narratives", "Narratives"], ["/monitoring", "Live monitoring"], ["/alerts", "Alerts"],
  ["/analyst", "Analyst dashboard"], ["/settings", "Settings"], ["/responsible-ai", "Responsible AI"],
] as const;

export function AppLayout() {
  const [dark, setDark] = useState(() => localStorage.getItem("theme") === "dark");
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);

  return (
    <div className="min-h-screen md:grid md:grid-cols-[15rem_1fr]">
      <aside className="border-b border-rule bg-panel md:border-b-0 md:border-r">
        <div className="px-5 py-5">
          <div className="font-serif text-xl font-semibold tracking-tight">Veritas AI</div>
          <div className="text-sm text-muted">Evidence before conclusions.</div>
        </div>
        <nav aria-label="Primary" className="flex flex-wrap gap-x-1 gap-y-0.5 px-3 pb-4 md:flex-col">
          {nav.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"}
              className={({ isActive }) => `rounded-sm px-2 py-1.5 text-sm ${isActive ? "bg-signal/10 font-medium text-signal" : "text-muted hover:text-ink"}`}>
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="min-w-0">
        <header className="flex items-center justify-between border-b border-rule px-6 py-3">
          <DataModeBadge />
          <button onClick={() => setDark(!dark)} aria-label="Toggle theme" className="rounded-sm p-2 text-muted hover:text-ink">
            {dark ? <Sun size={18} /> : <Moon size={18} />}
          </button>
        </header>
        <main className="px-6 py-8 md:px-10"><Outlet /></main>
      </div>
    </div>
  );
}
