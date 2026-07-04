import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { AppTopbar } from "@/components/app-topbar";
import { DestinationCard } from "@/components/tourism/cards";
import {
  FilterPanel,
  FilterSelect,
  SearchBar,
} from "@/components/tourism/filter-controls";
import {
  getSavedItemsFn,
  listDestinationsFn,
} from "@/functions/tourism-functions";
import { filterDestinations } from "@/services/tourism-filters";

export const destinationsSearchSchema = z.object({
  q: z.string().optional(),
  province: z.string().optional(),
  category: z.string().optional(),
});

export const Route = createFileRoute("/_app/destinations")({
  validateSearch: (search) => destinationsSearchSchema.parse(search),
  loader: async () => {
    const [destinations, savedItems] = await Promise.all([
      listDestinationsFn({ data: {} }),
      getSavedItemsFn(),
    ]);
    return { destinations, savedItems };
  },
  head: () => ({
    meta: [
      { title: "Destinations — Serendib Sri Lanka" },
      {
        name: "description",
        content:
          "Sri Lanka destinations with cultural notes, risks and AI-planner actions.",
      },
    ],
  }),
  component: Destinations,
});

function Destinations() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { destinations, savedItems } = Route.useLoaderData();
  const filteredDestinations = filterDestinations(destinations, {
    query: search.q,
    province: search.province,
    category: search.category,
  });
  const setSearch = (patch: Partial<typeof search>) =>
    navigate({
      search: (previous) => ({ ...previous, ...patch }),
    });

  return (
    <>
      <AppTopbar title="Destinations" />
      <div className="space-y-4 px-4 pb-8 lg:px-8">
        <SearchBar
          value={search.q ?? ""}
          onChange={(q) => setSearch({ q: q || undefined })}
          placeholder="Search destinations, provinces or activities"
        />
        <FilterPanel>
          <FilterSelect
            label="Province"
            value={search.province}
            options={[
              "Central Province",
              "Eastern Province",
              "Northern Province",
              "North Western Province",
              "Southern Province",
              "Sabaragamuwa Province",
              "Uva Province",
              "Western Province",
              "North Central Province",
            ]}
            onChange={(province) => setSearch({ province })}
          />
          <FilterSelect
            label="Category"
            value={search.category}
            options={[
              "Heritage",
              "Cultural",
              "Wildlife",
              "Beach",
              "Hill Country",
              "Nature",
            ]}
            onChange={(category) => setSearch({ category })}
          />
        </FilterPanel>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filteredDestinations.map((destination) => (
            <DestinationCard
              key={destination.id}
              destination={destination}
              savedItems={savedItems}
            />
          ))}
        </div>
      </div>
    </>
  );
}
