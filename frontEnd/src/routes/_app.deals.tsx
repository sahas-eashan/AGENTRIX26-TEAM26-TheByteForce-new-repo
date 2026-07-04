import { createFileRoute } from "@tanstack/react-router";
import { AppTopbar } from "@/components/app-topbar";
import { heroImages } from "@/lib/sri-lanka-data";
import { Calendar } from "lucide-react";

export const Route = createFileRoute("/_app/deals")({
  head: () => ({
    meta: [
      { title: "Deals — Serendib Sri Lanka" },
      {
        name: "description",
        content:
          "Seasonal Sri Lanka travel deals: monsoon-shoulder savings, group rates, and rail passes.",
      },
    ],
  }),
  component: Deals,
});

const deals = [
  {
    title: "Cultural Triangle Pass",
    subtitle: "Sigiriya + Polonnaruwa + Dambulla",
    off: "20% OFF",
    period: "Jun 1 – Jul 31",
    image: heroImages.sigiriya,
    gradient: "from-amber-500/80 to-rose-600/80",
  },
  {
    title: "Hill Country Rail Special",
    subtitle: "Reserved Kandy → Ella + Nuwara stay",
    off: "Early bird 25%",
    period: "Jul 1 – Aug 15",
    image: heroImages.ellaTrain,
    gradient: "from-sky-500/80 to-indigo-600/80",
  },
  {
    title: "Yala Leopard Pursuit",
    subtitle: "Dawn safari + eco-lodge 2N",
    off: "15% OFF",
    period: "Feb 1 – Jul 31",
    image: heroImages.yala,
    gradient: "from-emerald-600/80 to-teal-700/80",
  },
  {
    title: "Galle Heritage Escape",
    subtitle: "Fort boutique stay + walking tour",
    off: "Member 20%",
    period: "Year round",
    image: heroImages.galle,
    gradient: "from-orange-500/80 to-red-600/80",
  },
  {
    title: "Temple of the Tooth Pilgrim",
    subtitle: "Guided evening puja + dinner",
    off: "Flash 30%",
    period: "Jul 12 – Jul 14 (Poya week)",
    image: heroImages.kandy,
    gradient: "from-yellow-600/80 to-amber-700/80",
  },
  {
    title: "Mirissa Whale Window",
    subtitle: "Boat tour + beachfront 3N",
    off: "20% OFF",
    period: "Dec 1 – Apr 15",
    image: heroImages.mirissa,
    gradient: "from-cyan-500/80 to-blue-600/80",
  },
];

function Deals() {
  return (
    <>
      <AppTopbar title="Deals" />
      <div className="px-4 lg:px-8 pb-8 space-y-6">
        <div className="flex items-center justify-between">
          <p className="text-sm text-muted-foreground">
            Hand-picked seasonal promos · tuned to Sri Lanka's two monsoons
          </p>
          <button className="rounded-xl bg-primary text-primary-foreground text-sm font-semibold px-4 py-2.5 hover:bg-primary/90">
            + Add deal
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {deals.map((d) => (
            <article
              key={d.title}
              className="bg-card border border-border rounded-2xl overflow-hidden shadow-card hover:shadow-pop transition-all group"
            >
              <div className="relative aspect-[16/10] overflow-hidden">
                <img
                  src={d.image}
                  alt={d.title}
                  loading="lazy"
                  className="h-full w-full object-cover group-hover:scale-105 transition-transform duration-700"
                />
                <div
                  className={`absolute inset-0 bg-gradient-to-tr ${d.gradient} mix-blend-multiply`}
                />
                <div className="absolute inset-0 p-5 flex flex-col text-white">
                  <span className="self-start rounded-md bg-white/95 text-foreground text-[11px] font-bold px-2 py-1">
                    {d.off}
                  </span>
                  <div className="mt-auto">
                    <h3 className="text-2xl font-extrabold tracking-tight leading-tight drop-shadow">
                      {d.title}
                    </h3>
                    <p className="text-sm text-white/90 mt-1">{d.subtitle}</p>
                  </div>
                </div>
              </div>
              <div className="p-5">
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Calendar className="h-3.5 w-3.5" /> Promo period
                </div>
                <p className="text-sm font-semibold mt-1">{d.period}</p>
                <button className="mt-4 w-full rounded-xl bg-primary text-primary-foreground text-sm font-semibold py-2.5 hover:bg-primary/90">
                  See deal
                </button>
              </div>
            </article>
          ))}
        </div>
      </div>
    </>
  );
}
