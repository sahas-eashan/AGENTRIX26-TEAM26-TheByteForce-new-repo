import { createFileRoute } from "@tanstack/react-router";
import { AppTopbar } from "@/components/app-topbar";
import { liveDisruptions, monsoonAlerts } from "@/lib/sri-lanka-data";
import {
  CloudRain,
  Wind,
  Sun,
  Thermometer,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
} from "lucide-react";

export const Route = createFileRoute("/_app/monitor")({
  head: () => ({
    meta: [
      { title: "Live Monitor — Serendib" },
      {
        name: "description",
        content:
          "Live weather, transport and disruption feeds across Sri Lanka with auto-replan suggestions.",
      },
    ],
  }),
  component: Monitor,
});

const weather = [
  {
    city: "Colombo",
    temp: 30,
    cond: "Showers",
    icon: CloudRain,
    tone: "text-sky-600",
  },
  {
    city: "Kandy",
    temp: 24,
    cond: "Misty",
    icon: Wind,
    tone: "text-slate-500",
  },
  { city: "Ella", temp: 19, cond: "Clear", icon: Sun, tone: "text-amber-500" },
  {
    city: "Galle",
    temp: 29,
    cond: "Storms 4PM",
    icon: CloudRain,
    tone: "text-sky-600",
  },
  {
    city: "Trincomalee",
    temp: 32,
    cond: "Sunny",
    icon: Sun,
    tone: "text-amber-500",
  },
  {
    city: "Yala",
    temp: 33,
    cond: "Hot",
    icon: Thermometer,
    tone: "text-rose-500",
  },
];

function Monitor() {
  return (
    <>
      <AppTopbar title="Live Monitor" />
      <div className="px-4 lg:px-8 pb-8 space-y-6">
        <div className="flex items-center justify-between">
          <p className="text-sm text-muted-foreground">
            Open-Meteo + Sri Lanka Railways + Wildlife Dept feeds · refreshed
            every 5 min
          </p>
          <button className="inline-flex items-center gap-2 text-sm px-3 py-2 rounded-lg bg-card border border-border hover:bg-muted">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>

        {/* Weather grid */}
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
          {weather.map((w) => (
            <div
              key={w.city}
              className="bg-card border border-border rounded-2xl p-4 shadow-card"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm font-semibold">{w.city}</p>
                <w.icon className={`h-5 w-5 ${w.tone}`} />
              </div>
              <p className="text-3xl font-bold mt-2">{w.temp}°</p>
              <p className="text-xs text-muted-foreground">{w.cond}</p>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Monsoon */}
          <div className="bg-card border border-border rounded-2xl p-6 shadow-card">
            <h3 className="text-lg font-bold mb-1">Monsoon outlook</h3>
            <p className="text-sm text-muted-foreground mb-4">
              Two monsoons; opposite coasts. Plan accordingly.
            </p>
            <div className="space-y-3">
              {monsoonAlerts.map((m) => (
                <div
                  key={m.region}
                  className="rounded-xl border border-border p-4 flex items-center justify-between"
                >
                  <div>
                    <p className="font-semibold text-sm">{m.region}</p>
                    <p className="text-xs text-muted-foreground">
                      {m.status} · until {m.until}
                    </p>
                  </div>
                  <span
                    className={`text-xs font-semibold px-2.5 py-1 rounded-md ${m.level === "good" ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}
                  >
                    {m.level === "good" ? "Go" : "Watch"}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Disruptions */}
          <div className="bg-card border border-border rounded-2xl p-6 shadow-card">
            <h3 className="text-lg font-bold mb-1">Live disruptions</h3>
            <p className="text-sm text-muted-foreground mb-4">
              Replanner has draft alternatives ready.
            </p>
            <div className="space-y-3">
              {liveDisruptions.map((d) => {
                const Icon =
                  d.severity === "warn"
                    ? AlertTriangle
                    : d.severity === "ok"
                      ? CheckCircle2
                      : CloudRain;
                const tone =
                  d.severity === "warn"
                    ? "bg-amber-50 text-amber-700"
                    : d.severity === "ok"
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-sky-50 text-sky-700";
                return (
                  <div
                    key={d.id}
                    className="rounded-xl border border-border p-4"
                  >
                    <div className="flex items-start gap-3">
                      <div
                        className={`grid h-10 w-10 place-items-center rounded-xl shrink-0 ${tone}`}
                      >
                        <Icon className="h-4 w-4" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <p className="font-semibold text-sm">{d.title}</p>
                          <span className="text-[10px] text-muted-foreground whitespace-nowrap">
                            {d.time}
                          </span>
                        </div>
                        <p className="text-xs text-muted-foreground mt-1">
                          {d.detail}
                        </p>
                        <div className="mt-3 flex gap-2">
                          <button className="text-xs px-3 py-1.5 rounded-md bg-primary text-primary-foreground font-semibold">
                            Apply replan
                          </button>
                          <button className="text-xs px-3 py-1.5 rounded-md border border-border font-semibold text-muted-foreground">
                            Details
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
