import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { AppTopbar } from "@/components/app-topbar";
import { HotelCard } from "@/components/tourism/cards";
import { AddToTripButton } from "@/components/tourism/add-to-trip-button";
import {
  FilterPanel,
  FilterSelect,
  SearchBar,
} from "@/components/tourism/filter-controls";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  getSavedItemsFn,
  listDestinationsFn,
  listHotelsFn,
} from "@/functions/tourism-functions";

const searchSchema = z.object({
  q: z.string().optional(),
  destinationId: z.string().optional(),
  level: z.string().optional(),
  facility: z.string().optional(),
  maxPrice: z.number().optional(),
});

export const Route = createFileRoute("/_app/stays")({
  validateSearch: (search) => searchSchema.parse(search),
  loaderDeps: ({ search }) => search,
  loader: async ({ deps }) => {
    const [hotels, destinations, savedItems] = await Promise.all([
      listHotelsFn({ data: deps }),
      listDestinationsFn({ data: {} }),
      getSavedItemsFn(),
    ]);
    return { hotels, destinations, savedItems };
  },
  head: () => ({ meta: [{ title: "Hotels and Stays — Serendib" }] }),
  component: StaysPage,
});

function StaysPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { hotels, destinations, savedItems } = Route.useLoaderData();
  const setSearch = (patch: Partial<typeof search>) =>
    navigate({ search: (previous) => ({ ...previous, ...patch }) });

  return (
    <>
      <AppTopbar title="Hotels and Stays" />
      <div className="space-y-4 px-4 pb-8 lg:px-8">
        <div className="rounded-xl border border-border bg-card p-4 shadow-card">
          <div className="grid gap-3 md:grid-cols-[1fr_1fr_auto]">
            <SearchBar
              value={search.q ?? ""}
              onChange={(q) => setSearch({ q })}
              placeholder="Search stays, facilities or destinations"
            />
            <input
              className="h-11 rounded-xl border border-border bg-surface px-3 text-sm outline-none"
              placeholder="Dates placeholder: choose check-in / check-out"
            />
            <Button>Proposal only</Button>
          </div>
          <p className="mt-3 text-xs text-muted-foreground">
            Booking proposal UI only. No real payment or booking confirmation is
            implemented.
          </p>
        </div>
        <FilterPanel>
          <FilterSelect
            label="Destination"
            value={search.destinationId}
            options={destinations.map((destination) => destination.id)}
            onChange={(destinationId) => setSearch({ destinationId })}
          />
          <FilterSelect
            label="Stay level"
            value={search.level}
            options={[
              "Guesthouse",
              "Boutique",
              "Resort",
              "Eco lodge",
              "City hotel",
            ]}
            onChange={(level) => setSearch({ level })}
          />
          <FilterSelect
            label="Facility"
            value={search.facility}
            options={[
              "Pool",
              "Spa",
              "Beach",
              "Views",
              "Safari desk",
              "Family rooms",
            ]}
            onChange={(facility) => setSearch({ facility })}
          />
        </FilterPanel>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {hotels.map((hotel) => (
            <div key={hotel.id} className="space-y-3">
              <HotelCard hotel={hotel} savedItems={savedItems} />
              <div className="flex gap-2">
                <AddToTripButton
                  className="flex-1"
                  itemType="hotel"
                  itemId={hotel.id}
                />
                <Button className="flex-1" size="sm">
                  Request proposal
                </Button>
              </div>
            </div>
          ))}
        </div>
        <Badge variant="outline">Compare and save are local MVP actions.</Badge>
      </div>
    </>
  );
}
