import { createFileRoute, Link } from "@tanstack/react-router";
import {
  ArrowRight,
  Bell,
  CalendarDays,
  MapPin,
  Search,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { AppTopbar } from "@/components/app-topbar";
import {
  AlertCard,
  DestinationCard,
  EventCard,
  ExperienceCard,
  TripCard,
} from "@/components/tourism/cards";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { getHomeData } from "@/functions/tourism-functions";
import { fallbackImageFor } from "@/lib/fallback-images";

export const Route = createFileRoute("/_app/")({
  loader: () => getHomeData(),
  head: () => ({
    meta: [
      { title: "Serendib — Sri Lanka AI Trip Advisor" },
      {
        name: "description",
        content:
          "Plan Sri Lanka trips with destination discovery, saved places, live alerts and AI itinerary generation.",
      },
    ],
  }),
  component: Home,
});

function Home() {
  const {
    destinations,
    experiences,
    events,
    alerts,
    trips,
    savedItems,
    reviews,
  } = Route.useLoaderData();
  const activeTrip =
    trips.find((trip) => trip.status === "current") ??
    trips.find((trip) => trip.status === "upcoming");
  const primaryAlert = alerts[0];

  return (
    <>
      <AppTopbar title="Sri Lanka Trip Advisor" />
      <div className="px-4 pb-8 lg:px-8">
        <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-card">
          <div className="grid lg:grid-cols-[1.1fr_0.9fr]">
            <div className="p-6 md:p-8">
              <Badge className="bg-primary-soft text-primary hover:bg-primary-soft">
                AI-first planning for Sri Lanka
              </Badge>
              <h1 className="mt-4 max-w-3xl text-3xl font-bold tracking-tight md:text-5xl">
                Build a safer, smarter Sri Lanka route around weather, culture
                and time.
              </h1>
              <p className="mt-4 max-w-2xl text-sm leading-6 text-muted-foreground md:text-base">
                Discover real destinations, save places, check demonstration
                travel alerts, and generate itinerary previews through a
                backend-ready AI adapter.
              </p>
              <div className="mt-6 flex max-w-2xl flex-col gap-3 rounded-xl border border-border bg-surface p-2 shadow-soft sm:flex-row">
                <label className="flex flex-1 items-center gap-2 px-2">
                  <Search className="h-4 w-4 text-muted-foreground" />
                  <input
                    className="h-10 flex-1 bg-transparent text-sm outline-none"
                    placeholder="Search Sigiriya, Ella, Galle, safari..."
                  />
                </label>
                <Button asChild className="sm:w-auto">
                  <Link to="/discover" search={{ tab: "destinations" }}>
                    Search destinations
                  </Link>
                </Button>
              </div>
              <div className="mt-5 flex flex-wrap gap-3">
                <Button asChild size="lg">
                  <Link to="/planner">
                    <Sparkles /> Start AI trip planner
                  </Link>
                </Button>
                <Button asChild variant="outline" size="lg">
                  <Link to="/map">
                    <MapPin /> Open map
                  </Link>
                </Button>
              </div>
            </div>
            <div className="relative min-h-72">
              <img
                src={
                  destinations[0]?.image ??
                  fallbackImageFor(destinations[0]?.name ?? "Sri Lanka coast")
                }
                alt={destinations[0]?.name ?? "Sri Lanka travel hero"}
                className="absolute inset-0 h-full w-full object-cover"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-black/10 to-transparent" />
              <div className="absolute bottom-5 left-5 right-5 rounded-xl bg-white/90 p-4 shadow-pop backdrop-blur">
                <p className="text-xs font-semibold uppercase tracking-wider text-primary">
                  Recommended next
                </p>
                <p className="mt-1 font-bold">{destinations[0]?.name}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {destinations[0]?.summary ??
                    "Summary unavailable from external providers."}
                </p>
              </div>
            </div>
          </div>
        </section>

        <div className="mt-6 grid gap-6 xl:grid-cols-[1fr_360px]">
          <div className="space-y-6">
            <SectionHeader
              title="Featured destinations"
              to="/discover"
              search={{ tab: "destinations" }}
            />
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {destinations.slice(0, 3).map((destination) => (
                <DestinationCard
                  key={destination.id}
                  destination={destination}
                  savedItems={savedItems}
                />
              ))}
            </div>

            <SectionHeader title="Popular experiences" to="/experiences" />
            <div className="grid gap-4 md:grid-cols-2">
              {experiences.slice(0, 4).map((experience) => (
                <ExperienceCard
                  key={experience.id}
                  experience={experience}
                  savedItems={savedItems}
                />
              ))}
            </div>

            <SectionHeader
              title="Upcoming events"
              to="/discover"
              search={{ tab: "events" }}
            />
            <div className="grid gap-4 md:grid-cols-2">
              {events.slice(0, 2).map((event) => (
                <EventCard
                  key={event.id}
                  event={event}
                  savedItems={savedItems}
                />
              ))}
            </div>
          </div>

          <aside className="space-y-6">
            {activeTrip ? (
              <div>
                <div className="mb-3 flex items-center gap-2">
                  <CalendarDays className="h-4 w-4 text-primary" />
                  <h2 className="font-bold">Active or upcoming trip</h2>
                </div>
                <TripCard trip={activeTrip} />
              </div>
            ) : null}

            {primaryAlert ? (
              <div>
                <div className="mb-3 flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 text-primary" />
                  <h2 className="font-bold">Travel alert summary</h2>
                </div>
                <AlertCard alert={primaryAlert} />
              </div>
            ) : null}

            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <div className="flex items-center gap-2">
                <Bell className="h-4 w-4 text-primary" />
                <h2 className="font-bold">Recommended content</h2>
              </div>
              <div className="mt-4 space-y-3">
                {reviews.slice(0, 3).map((review) => (
                  <div key={review.id} className="rounded-lg bg-muted p-3">
                    <p className="text-sm font-semibold">{review.title}</p>
                    <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                      {review.body}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </aside>
        </div>
      </div>
    </>
  );
}

function SectionHeader({
  title,
  to,
  search,
}: {
  title: string;
  to: string;
  search?: Record<string, string>;
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <h2 className="text-xl font-bold tracking-tight">{title}</h2>
      <Button asChild variant="ghost" size="sm">
        <Link to={to} search={search}>
          View all <ArrowRight />
        </Link>
      </Button>
    </div>
  );
}
