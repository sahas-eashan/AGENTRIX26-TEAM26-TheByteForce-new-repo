import { Link, useRouterState } from "@tanstack/react-router";
import {
  LayoutDashboard,
  Compass,
  Sparkles,
  LogOut,
  MapPin,
  BedDouble,
  Bell,
  MessageSquareText,
  Route as RouteIcon,
  ShieldAlert,
  TentTree,
} from "lucide-react";
import { cn } from "@/lib/utils";

type NavItem = {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  badge?: string;
};
const nav: NavItem[] = [
  { to: "/", label: "Home", icon: LayoutDashboard },
  { to: "/planner", label: "AI Planner", icon: Sparkles, badge: "Core" },
  { to: "/discover", label: "Discover", icon: Compass },
  { to: "/experiences", label: "Experiences", icon: TentTree },
  { to: "/map", label: "Map", icon: MapPin },
  { to: "/trips", label: "My Trips", icon: RouteIcon },
  { to: "/alerts", label: "Alerts", icon: ShieldAlert },
  { to: "/stays", label: "Stays", icon: BedDouble },
  { to: "/community", label: "Community", icon: MessageSquareText },
  { to: "/monitor", label: "Live Monitor", icon: Bell },
];

export function AppSidebar() {
  const { location } = useRouterState();
  return (
    <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-border bg-sidebar h-screen sticky top-0">
      <div className="flex items-center gap-2 px-6 py-6">
        <div className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-ocean text-white shadow-pop">
          <MapPin className="h-5 w-5" />
        </div>
        <div>
          <p className="text-lg font-bold tracking-tight">Serendib</p>
          <p className="text-[11px] text-muted-foreground -mt-0.5">
            AI Travel · Sri Lanka
          </p>
        </div>
      </div>

      <nav className="flex-1 px-3 space-y-1">
        {nav.map(({ to, label, icon: Icon, badge }) => {
          const active = location.pathname === to;
          return (
            <Link
              key={to}
              to={to}
              className={cn(
                "group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all",
                active
                  ? "bg-sidebar-accent text-sidebar-accent-foreground shadow-pop"
                  : "text-sidebar-foreground/80 hover:bg-muted hover:text-foreground",
              )}
            >
              <Icon className="h-[18px] w-[18px]" />
              <span className="flex-1">{label}</span>
              {badge && (
                <span
                  className={cn(
                    "rounded-md px-1.5 py-0.5 text-[10px] font-semibold",
                    active
                      ? "bg-white/20 text-white"
                      : "bg-primary-soft text-primary",
                  )}
                >
                  {badge}
                </span>
              )}
            </Link>
          );
        })}
      </nav>

      <div className="m-4 rounded-2xl bg-gradient-ocean p-4 text-white shadow-pop overflow-hidden relative">
        <div className="absolute -right-6 -bottom-6 h-24 w-24 rounded-full bg-white/10" />
        <div className="absolute -right-2 -top-8 h-16 w-16 rounded-full bg-white/10" />
        <p className="text-sm font-semibold relative">AI trip advisor</p>
        <p className="text-xs text-white/80 mt-1 relative">
          Generate routes, check risk and replan days through a backend-ready
          adapter.
        </p>
        <Link
          to="/planner"
          className="mt-3 block w-full rounded-lg bg-white py-2 text-center text-xs font-semibold text-primary relative"
        >
          Start planning
        </Link>
      </div>

      <div className="border-t border-sidebar-border px-3 py-3">
        <button
          onClick={() =>
            window.alert(
              "Demo mode uses a local traveller profile, so there is no active session to log out from yet.",
            )
          }
          className="flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm text-muted-foreground hover:bg-muted"
        >
          <LogOut className="h-4 w-4" /> Log out
        </button>
      </div>
    </aside>
  );
}
