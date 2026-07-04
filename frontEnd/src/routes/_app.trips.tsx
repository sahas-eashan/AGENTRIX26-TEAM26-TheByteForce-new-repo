import { createFileRoute, Link } from "@tanstack/react-router";
import { z } from "zod";
import { AppTopbar } from "@/components/app-topbar";
import { TripCard } from "@/components/tourism/cards";
import { EmptyState } from "@/components/tourism/state";
import { Button } from "@/components/ui/button";
import { listTripsFn } from "@/functions/tourism-functions";

export const tripStatusSearchSchema = z.object({
  status: z
    .enum(["current", "upcoming", "previous", "draft"])
    .optional()
    .catch("current"),
});

export const Route = createFileRoute("/_app/trips")({
  validateSearch: (search) => tripStatusSearchSchema.parse(search),
  loaderDeps: ({ search }) => search,
  loader: ({ deps }) => listTripsFn({ data: { status: deps.status } }),
  head: () => ({ meta: [{ title: "My Trips — Serendib" }] }),
  component: TripsPage,
});

function TripsPage() {
  const search = Route.useSearch();
  const trips = Route.useLoaderData();
  const activeStatus = search.status ?? "current";
  return (
    <>
      <AppTopbar title="My Trips" />
      <div className="px-4 pb-8 lg:px-8">
        <div className="mb-5 flex gap-2 overflow-x-auto">
          {(["current", "upcoming", "previous", "draft"] as const).map(
            (status) => (
              <Link
                key={status}
                to="/trips"
                search={{ status }}
                className={`rounded-lg px-4 py-2 text-sm font-semibold capitalize ${activeStatus === status ? "bg-primary text-primary-foreground shadow-pop" : "border border-border bg-card text-muted-foreground"}`}
              >
                {status}
              </Link>
            ),
          )}
        </div>
        {trips.length ? (
          <div className="grid gap-4 lg:grid-cols-2">
            {trips.map((trip) => (
              <TripCard key={trip.id} trip={trip} />
            ))}
          </div>
        ) : (
          <EmptyState
            title="No trips in this status"
            detail="Create a plan from the AI planner or save places from Discover."
          />
        )}
        <Button asChild className="mt-6">
          <Link to="/planner">Create with AI planner</Link>
        </Button>
      </div>
    </>
  );
}
