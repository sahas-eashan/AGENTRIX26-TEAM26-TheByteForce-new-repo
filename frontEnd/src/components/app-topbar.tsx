import { Link } from "@tanstack/react-router";
import { Bell, Search } from "lucide-react";

export function AppTopbar({ title }: { title: string }) {
  return (
    <header className="flex items-center justify-between gap-4 px-4 lg:px-8 py-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
      </div>
      <div className="flex items-center gap-3">
        <div className="hidden md:flex items-center gap-2 rounded-xl bg-surface border border-border px-3.5 py-2 w-72 shadow-soft">
          <Search className="h-4 w-4 text-muted-foreground" />
          <input
            placeholder="Search destinations, dates…"
            className="bg-transparent text-sm w-full outline-none placeholder:text-muted-foreground"
          />
        </div>
        <Link
          to="/alerts"
          aria-label="Open travel alerts"
          className="relative grid h-10 w-10 place-items-center rounded-xl border border-border bg-surface shadow-soft"
        >
          <Bell className="h-4 w-4" />
          <span className="absolute top-2 right-2 h-2 w-2 rounded-full bg-destructive" />
        </Link>
        <div className="flex items-center gap-3 rounded-xl bg-surface border border-border pl-2 pr-4 py-1.5 shadow-soft">
          <div className="h-8 w-8 rounded-lg bg-gradient-sunset grid place-items-center text-white text-sm font-semibold">
            R
          </div>
          <div className="hidden sm:block leading-tight">
            <p className="text-sm font-semibold">Ruwan P.</p>
            <p className="text-[11px] text-muted-foreground">Trip Planner</p>
          </div>
        </div>
      </div>
    </header>
  );
}
