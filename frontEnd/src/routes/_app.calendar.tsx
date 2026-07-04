import { createFileRoute, Link } from "@tanstack/react-router";
import { AppTopbar } from "@/components/app-topbar";
import { ChevronLeft, ChevronRight, MapPin, Clock, Users } from "lucide-react";
import { useState } from "react";
import { heroImages } from "@/lib/sri-lanka-data";

export const Route = createFileRoute("/_app/calendar")({
  head: () => ({
    meta: [
      { title: "Itinerary Calendar — Serendib" },
      {
        name: "description",
        content:
          "Monthly view of all Sri Lanka trips with monsoon shading and disruption flags.",
      },
    ],
  }),
  component: CalendarPage,
});

const events: Record<
  number,
  {
    title: string;
    tag: "culture" | "beach" | "wildlife" | "rail";
    days?: number;
  }
> = {
  3: { title: "Cultural Triangle", tag: "culture", days: 4 },
  9: { title: "Tea Country Rail", tag: "rail", days: 3 },
  12: { title: "Yala Safari", tag: "wildlife", days: 2 },
  15: { title: "South Coast Escape", tag: "beach", days: 5 },
  22: { title: "Sigiriya Sunrise", tag: "culture" },
  26: { title: "Mirissa Whales", tag: "beach", days: 2 },
};

const tagColors: Record<string, string> = {
  culture: "bg-primary-soft border-l-4 border-primary text-primary",
  beach: "bg-amber-50 border-l-4 border-amber-500 text-amber-700",
  wildlife: "bg-emerald-50 border-l-4 border-emerald-600 text-emerald-700",
  rail: "bg-violet-50 border-l-4 border-violet-600 text-violet-700",
};

function CalendarPage() {
  const [selected, setSelected] = useState(15);
  const [view, setView] = useState<"Day" | "Week" | "Month">("Month");
  const daysInMonth = 31;
  const startOffset = 6; // July starts Sat

  return (
    <>
      <AppTopbar title="Itinerary Calendar" />
      <div className="px-4 lg:px-8 pb-8">
        <div className="grid grid-cols-1 xl:grid-cols-[1fr_340px] gap-6">
          <div className="bg-card border border-border rounded-2xl shadow-card overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-border">
              <div className="flex items-center gap-3">
                <h3 className="text-lg font-bold">July 2026</h3>
                <div className="flex gap-1">
                  <button
                    onClick={() => setSelected((day) => Math.max(1, day - 1))}
                    className="grid h-8 w-8 place-items-center rounded-lg border border-border hover:bg-muted"
                    aria-label="Previous day"
                  >
                    <ChevronLeft className="h-4 w-4" />
                  </button>
                  <button
                    onClick={() =>
                      setSelected((day) => Math.min(daysInMonth, day + 1))
                    }
                    className="grid h-8 w-8 place-items-center rounded-lg border border-border hover:bg-muted"
                    aria-label="Next day"
                  >
                    <ChevronRight className="h-4 w-4" />
                  </button>
                </div>
              </div>
              <div className="flex gap-1 bg-muted rounded-lg p-1">
                {(["Day", "Week", "Month"] as const).map((v) => (
                  <button
                    key={v}
                    onClick={() => setView(v)}
                    className={`px-3 py-1.5 text-xs font-semibold rounded-md ${view === v ? "bg-primary text-primary-foreground shadow-pop" : "text-muted-foreground"}`}
                  >
                    {v}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-7 border-b border-border">
              {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => (
                <div
                  key={d}
                  className="px-3 py-2 text-xs font-semibold text-muted-foreground text-center"
                >
                  {d}
                </div>
              ))}
            </div>

            <div className="grid grid-cols-7">
              {Array.from({ length: startOffset }).map((_, i) => (
                <div
                  key={`pad-${i}`}
                  className="aspect-square border-r border-b border-border bg-muted/30"
                />
              ))}
              {Array.from({ length: daysInMonth }).map((_, i) => {
                const day = i + 1;
                const ev = events[day];
                const isSel = day === selected;
                return (
                  <button
                    key={day}
                    onClick={() => setSelected(day)}
                    className={`aspect-square border-r border-b border-border p-2 text-left flex flex-col gap-1 transition-colors ${isSel ? "bg-primary-soft/40" : "hover:bg-muted/40"}`}
                  >
                    <span
                      className={`text-sm font-semibold ${isSel ? "text-primary" : "text-foreground"}`}
                    >
                      {day}
                    </span>
                    {ev && (
                      <div
                        className={`rounded-md px-1.5 py-1 text-[10px] font-semibold leading-tight ${tagColors[ev.tag]}`}
                      >
                        {ev.title}
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Detail panel */}
          <aside className="bg-card border border-border rounded-2xl shadow-card overflow-hidden">
            <div className="relative aspect-[4/3]">
              <img
                src={heroImages.mirissa}
                alt="Trip"
                className="h-full w-full object-cover"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-black/60 to-transparent" />
              <div className="absolute bottom-4 left-4 text-white">
                <p className="text-xs uppercase tracking-wider text-white/80">
                  South Coast Escape
                </p>
                <h3 className="text-xl font-bold">
                  Galle · Mirissa · Tangalle
                </h3>
              </div>
            </div>
            <div className="p-5 space-y-4">
              <div className="grid grid-cols-3 gap-3 text-center">
                <div>
                  <Clock className="h-4 w-4 mx-auto text-muted-foreground" />
                  <p className="text-[11px] text-muted-foreground mt-1">
                    Duration
                  </p>
                  <p className="text-sm font-bold">5D 4N</p>
                </div>
                <div>
                  <Users className="h-4 w-4 mx-auto text-muted-foreground" />
                  <p className="text-[11px] text-muted-foreground mt-1">
                    Guests
                  </p>
                  <p className="text-sm font-bold">2 adults</p>
                </div>
                <div>
                  <MapPin className="h-4 w-4 mx-auto text-muted-foreground" />
                  <p className="text-[11px] text-muted-foreground mt-1">
                    Stops
                  </p>
                  <p className="text-sm font-bold">4</p>
                </div>
              </div>

              <div>
                <p className="text-xs uppercase tracking-wider text-muted-foreground font-semibold mb-2">
                  Meeting points
                </p>
                <div className="space-y-3">
                  <div className="rounded-xl border border-border p-3">
                    <p className="text-[10px] uppercase tracking-wider text-muted-foreground font-semibold">
                      Airport
                    </p>
                    <p className="text-sm font-semibold mt-1">
                      Bandaranaike Intl (CMB)
                    </p>
                    <p className="text-xs text-muted-foreground">
                      15 Jul 2026 · 09:40
                    </p>
                  </div>
                  <div className="rounded-xl border border-border p-3">
                    <p className="text-[10px] uppercase tracking-wider text-muted-foreground font-semibold">
                      Rail
                    </p>
                    <p className="text-sm font-semibold mt-1">
                      Colombo Fort → Galle
                    </p>
                    <p className="text-xs text-muted-foreground">
                      15 Jul · 12:30 coastal line
                    </p>
                  </div>
                </div>
              </div>

              <Link
                to="/trips"
                className="block w-full rounded-xl bg-primary py-2.5 text-center text-sm font-semibold text-primary-foreground hover:bg-primary/90"
              >
                Open trip
              </Link>
            </div>
          </aside>
        </div>
      </div>
    </>
  );
}
