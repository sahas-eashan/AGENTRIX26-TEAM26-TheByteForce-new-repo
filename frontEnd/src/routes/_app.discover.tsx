import { createFileRoute, Link } from "@tanstack/react-router";
import { CalendarDays, Grid2X2, List, Utensils } from "lucide-react";
import { z } from "zod";
import { AppTopbar } from "@/components/app-topbar";
import {
  DestinationCard,
  EventCard,
  ExperienceCard,
  RestaurantCard,
} from "@/components/tourism/cards";
import { EmptyState } from "@/components/tourism/state";
import {
  FilterPanel,
  FilterSelect,
  SearchBar,
} from "@/components/tourism/filter-controls";
import { AddToTripButton } from "@/components/tourism/add-to-trip-button";
import { SaveButton } from "@/components/tourism/save-button";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  getSavedItemsFn,
  listDestinationsFn,
  listEventsFn,
  listExperiencesFn,
  listRestaurantsFn,
} from "@/functions/tourism-functions";

export const discoverSearchSchema = z.object({
  tab: z
    .enum(["destinations", "food", "events", "saved"])
    .optional()
    .catch("destinations"),
  q: z.string().optional(),
  province: z.string().optional(),
  category: z.string().optional(),
  budget: z.string().optional(),
  season: z.string().optional(),
  activity: z.string().optional(),
  cuisine: z.string().optional(),
  dietary: z.string().optional(),
  priceRange: z.string().optional(),
  openNow: z.boolean().optional(),
  location: z.string().optional(),
  view: z.enum(["list", "calendar"]).optional().catch("list"),
});

export const Route = createFileRoute("/_app/discover")({
  validateSearch: (search) => discoverSearchSchema.parse(search),
  loaderDeps: ({ search }) => search,
  loader: async ({ deps }) => {
    const [destinations, restaurants, events, experiences, savedItems] =
      await Promise.all([
        listDestinationsFn({
          data: {
            query: deps.q,
            province: deps.province,
            category: deps.category,
            budget: deps.budget,
            season: deps.season,
            activity: deps.activity,
          },
        }),
        listRestaurantsFn({
          data: {
            query: deps.q,
            cuisine: deps.cuisine,
            dietary: deps.dietary,
            priceRange: deps.priceRange,
            openNow: deps.openNow,
          },
        }),
        listEventsFn({
          data: {
            query: deps.q,
            location: deps.location,
            category: deps.category,
            view: deps.view,
          },
        }),
        listExperiencesFn({ data: { query: deps.q, category: deps.category } }),
        getSavedItemsFn(),
      ]);
    return { destinations, restaurants, events, experiences, savedItems };
  },
  head: () => ({ meta: [{ title: "Discover Sri Lanka — Serendib" }] }),
  component: Discover,
});

function Discover() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { destinations, restaurants, events, experiences, savedItems } =
    Route.useLoaderData();
  const activeTab = search.tab ?? "destinations";
  const activeView = search.view ?? "list";

  const setSearch = (patch: Partial<typeof search>) =>
    navigate({
      search: (previous) => ({ ...previous, ...patch }),
    });

  return (
    <>
      <AppTopbar title="Discover" />
      <div className="px-4 pb-8 lg:px-8">
        <div className="mb-5 flex gap-2 overflow-x-auto">
          {[
            ["destinations", "Destinations"],
            ["food", "Food"],
            ["events", "Events"],
            ["saved", "Saved"],
          ].map(([tab, label]) => {
            const nextTab = tab as NonNullable<typeof search.tab>;
            return (
              <Link
                key={tab}
                to="/discover"
                search={{ ...search, tab: nextTab }}
                className={`rounded-lg px-4 py-2 text-sm font-semibold ${activeTab === tab ? "bg-primary text-primary-foreground shadow-pop" : "border border-border bg-card text-muted-foreground"}`}
              >
                {label}
              </Link>
            );
          })}
        </div>

        {activeTab === "destinations" ? (
          <div className="space-y-4">
            <SearchBar
              value={search.q ?? ""}
              onChange={(q) => setSearch({ q })}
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
              <FilterSelect
                label="Budget"
                value={search.budget}
                options={["low", "mid", "high"]}
                onChange={(budget) => setSearch({ budget })}
              />
              <FilterSelect
                label="Season"
                value={search.season}
                options={[
                  "Year-round",
                  "Dec-Mar",
                  "Jan-Apr",
                  "Feb-Jul",
                  "Jun-Aug",
                  "Jul-Sep",
                  "Nov-Apr",
                ]}
                onChange={(season) => setSearch({ season })}
              />
              <FilterSelect
                label="Activity"
                value={search.activity}
                options={[
                  "history",
                  "hiking",
                  "wildlife",
                  "beach",
                  "rail",
                  "food",
                  "temples",
                  "tea",
                ]}
                onChange={(activity) => setSearch({ activity })}
              />
            </FilterPanel>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {destinations.map((destination) => (
                <DestinationCard
                  key={destination.id}
                  destination={destination}
                  savedItems={savedItems}
                />
              ))}
            </div>
          </div>
        ) : null}

        {activeTab === "food" ? (
          <div className="space-y-4">
            <SearchBar
              value={search.q ?? ""}
              onChange={(q) => setSearch({ q })}
              placeholder="Search restaurants or cuisines"
            />
            <FilterPanel>
              <FilterSelect
                label="Cuisine"
                value={search.cuisine}
                options={[
                  "Sri Lankan",
                  "Cafe",
                  "Seafood",
                  "South Indian",
                  "Vegetarian",
                  "BBQ",
                ]}
                onChange={(cuisine) => setSearch({ cuisine })}
              />
              <FilterSelect
                label="Dietary"
                value={search.dietary}
                options={[
                  "Vegetarian",
                  "Vegan",
                  "Gluten-free options",
                  "Halal options",
                ]}
                onChange={(dietary) => setSearch({ dietary })}
              />
              <FilterSelect
                label="Price"
                value={search.priceRange}
                options={["$", "$$", "$$$"]}
                onChange={(priceRange) => setSearch({ priceRange })}
              />
              <FilterSelect
                label="Status"
                value={search.openNow ? "Open now" : undefined}
                options={["Open now"]}
                onChange={(value) =>
                  setSearch({
                    openNow: value === "Open now" ? true : undefined,
                  })
                }
              />
            </FilterPanel>
            <div className="grid gap-4 lg:grid-cols-2">
              {restaurants.map((restaurant) => (
                <RestaurantCard
                  key={restaurant.id}
                  restaurant={restaurant}
                  savedItems={savedItems}
                />
              ))}
            </div>
          </div>
        ) : null}

        {activeTab === "events" ? (
          <div className="space-y-4">
            <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
              <SearchBar
                value={search.q ?? ""}
                onChange={(q) => setSearch({ q })}
                placeholder="Search events, festivals or locations"
              />
              <div className="flex gap-2">
                <Button
                  variant={activeView === "list" ? "default" : "outline"}
                  size="sm"
                  onClick={() => setSearch({ view: "list" })}
                >
                  <List /> List
                </Button>
                <Button
                  variant={activeView === "calendar" ? "default" : "outline"}
                  size="sm"
                  onClick={() => setSearch({ view: "calendar" })}
                >
                  <Grid2X2 /> Calendar
                </Button>
              </div>
            </div>
            <FilterPanel>
              <FilterSelect
                label="Location"
                value={search.location}
                options={[
                  "Islandwide",
                  "Colombo",
                  "Kandy",
                  "Galle",
                  "Kataragama",
                  "Anuradhapura",
                  "Cultural Triangle",
                  "Arugam Bay",
                  "Nuwara Eliya",
                  "Yala",
                ]}
                onChange={(location) => setSearch({ location })}
              />
              <FilterSelect
                label="Category"
                value={search.category}
                options={["Festival", "Culture", "Food", "Sport", "Nature"]}
                onChange={(category) => setSearch({ category })}
              />
            </FilterPanel>
            {activeView === "calendar" ? (
              <div className="grid gap-3 rounded-xl border border-border bg-card p-4 md:grid-cols-3">
                {events.map((event) => (
                  <div key={event.id} className="rounded-lg bg-muted p-3">
                    <p className="flex items-center gap-2 text-xs text-muted-foreground">
                      <CalendarDays className="h-3.5 w-3.5" />
                      {event.startsAt ?? "Date unavailable"}
                    </p>
                    <p className="mt-1 font-semibold">{event.title}</p>
                    <p className="text-xs text-muted-foreground">
                      {event.location}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="grid gap-4 lg:grid-cols-2">
                {events.map((event) => (
                  <EventCard
                    key={event.id}
                    event={event}
                    savedItems={savedItems}
                  />
                ))}
              </div>
            )}
          </div>
        ) : null}

        {activeTab === "saved" ? (
          <div className="space-y-4">
            {savedItems.length ? (
              <div className="grid gap-4 lg:grid-cols-2">
                {savedItems.map((item) => {
                  const destination = destinations.find(
                    (candidate) => candidate.id === item.itemId,
                  );
                  const restaurant = restaurants.find(
                    (candidate) => candidate.id === item.itemId,
                  );
                  const event = events.find(
                    (candidate) => candidate.id === item.itemId,
                  );
                  const experience = experiences.find(
                    (candidate) => candidate.id === item.itemId,
                  );
                  return (
                    <div
                      key={item.id}
                      className="rounded-xl border border-border bg-card p-4 shadow-card"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <Badge variant="secondary">{item.itemType}</Badge>
                          <h3 className="mt-2 font-bold">
                            {destination?.name ??
                              restaurant?.name ??
                              event?.title ??
                              experience?.title ??
                              item.itemId}
                          </h3>
                          <p className="text-sm text-muted-foreground">
                            Saved for later planning
                          </p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <AddToTripButton
                            itemType={item.itemType}
                            itemId={item.itemId}
                          />
                          <SaveButton
                            itemType={item.itemType}
                            itemId={item.itemId}
                            saved
                          />
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <EmptyState
                title="No saved travel ideas yet"
                detail="Save destinations, restaurants, events and experiences while browsing. They will appear here and can be added to trips."
              />
            )}
          </div>
        ) : null}

        {activeTab !== "saved" &&
        !destinations.length &&
        !restaurants.length &&
        !events.length ? (
          <EmptyState
            title="No matches"
            detail="Try clearing a filter or searching a broader Sri Lankan region."
          />
        ) : null}

        <div className="mt-6 rounded-xl border border-border bg-primary-soft/60 p-4">
          <p className="flex items-center gap-2 text-sm font-semibold text-primary">
            <Utensils className="h-4 w-4" />
            Saved, add-to-trip and filter actions are wired for local MVP
            persistence.
          </p>
        </div>
      </div>
    </>
  );
}
