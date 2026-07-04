import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  BedDouble,
  CalendarDays,
  CheckCircle2,
  Eye,
  MapPin,
  Route as RouteIcon,
  Sparkles,
  Utensils,
} from "lucide-react";
import { AppTopbar } from "@/components/app-topbar";
import { AddToTripButton } from "@/components/tourism/add-to-trip-button";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { StaticMap } from "@/components/tourism/static-map";
import type { SavedItem } from "@/domain/tourism";
import {
  getHomeData,
  listHotelsFn,
  listRestaurantsFn,
} from "@/functions/tourism-functions";
import { tripMapPoints } from "@/lib/map-points";

export const Route = createFileRoute("/_app/map")({
  loader: async () => {
    const [homeData, restaurants, hotels] = await Promise.all([
      getHomeData(),
      listRestaurantsFn({ data: {} }),
      listHotelsFn({ data: {} }),
    ]);
    return { ...homeData, restaurants, hotels };
  },
  head: () => ({ meta: [{ title: "Interactive Map — Serendib" }] }),
  component: MapPage,
});

/**
 * Unified map-side representation for catalogue, alert, and trip locations.
 *
 * Catalogue items keep their real `itemType`/`itemId` so map actions can reuse
 * the same Add-to-trip server function as cards and details pages. Label-only
 * points are still useful because the StaticMap API can geocode them server-side.
 */
type Marker = {
  id: string;
  itemId?: string;
  itemType?: SavedItem["itemType"];
  type:
    | "destinations"
    | "experiences"
    | "restaurants"
    | "hotels"
    | "events"
    | "alerts"
    | "trips";
  label: string;
  mapLabel?: string;
  detail: string;
  href?: string;
  saved?: boolean;
  addedToTrip?: boolean;
  lat?: number;
  lng?: number;
};

const typeIcon = {
  destinations: MapPin,
  experiences: Sparkles,
  restaurants: Utensils,
  hotels: BedDouble,
  events: CalendarDays,
  alerts: AlertTriangle,
  trips: RouteIcon,
};

function MapPage() {
  const data = Route.useLoaderData();
  const [activeTypes, setActiveTypes] = useState<Marker["type"][]>([
    "destinations",
    "experiences",
    "restaurants",
    "hotels",
    "events",
    "alerts",
    "trips",
  ]);
  const [selected, setSelected] = useState<Marker | undefined>();
  const [viewedMarkerIds, setViewedMarkerIds] = useState<string[]>([]);

  const markers = useMemo<Marker[]>(() => {
    // Most non-destination records point at a destination instead of carrying
    // their own coordinates. Build lookup tables once so every marker can still
    // render on the real map when that relationship exists.
    const destinationsById = new Map(
      data.destinations.map((destination) => [destination.id, destination]),
    );
    // Saved and added are separate user intents. A saved item may not be in the
    // draft trip yet, while an added item should appear in the trip/location list.
    const savedKeys = new Set(
      data.savedItems.map((item) => markerKey(item.itemType, item.itemId)),
    );
    const addedItemIds = new Set(
      data.trips.flatMap((trip) => [
        ...trip.destinationIds,
        ...trip.savedItemIds,
      ]),
    );
    const markerFlags = (itemType: SavedItem["itemType"], itemId: string) => ({
      itemId,
      itemType,
      saved: savedKeys.has(markerKey(itemType, itemId)),
      addedToTrip: addedItemIds.has(itemId),
    });
    const locationFromDestination = (destinationId: string | undefined) => {
      const destination = destinationId
        ? destinationsById.get(destinationId)
        : undefined;
      return {
        lat: destination?.location.lat,
        lng: destination?.location.lng,
      };
    };

    // Keep all visible map points in one collection so filters, selected place
    // details, viewed history, and added/saved lists all stay in sync.
    return [
      ...data.destinations.map((destination) => ({
        id: destination.id,
        type: "destinations" as const,
        ...markerFlags("destination", destination.id),
        label: destination.name,
        detail: destination.summary ?? "Summary unavailable",
        href: `/destinations/${destination.slug}`,
        lat: destination.location.lat,
        lng: destination.location.lng,
      })),
      ...data.experiences.slice(0, 8).map((experience) => {
        const destination = destinationsById.get(experience.destinationId);
        return {
          id: experience.id,
          type: "experiences" as const,
          ...markerFlags("experience", experience.id),
          label: experience.title,
          mapLabel: `${experience.title}, ${destination?.name ?? "Sri Lanka"}`,
          detail: experience.description ?? "Description unavailable",
          href: `/experiences/${experience.id}`,
          lat: destination?.location.lat,
          lng: destination?.location.lng,
        };
      }),
      ...data.restaurants.map((restaurant) => ({
        id: restaurant.id,
        type: "restaurants" as const,
        ...markerFlags("restaurant", restaurant.id),
        label: restaurant.name,
        mapLabel: `${restaurant.name}, ${restaurant.location}, Sri Lanka`,
        detail:
          restaurant.summary ??
          `${restaurant.cuisine.join(", ") || "Restaurant"} in ${
            restaurant.location
          }`,
        href: `/discover?tab=food&q=${encodeURIComponent(restaurant.name)}`,
        ...locationFromDestination(restaurant.destinationId),
      })),
      ...data.hotels.map((hotel) => ({
        id: hotel.id,
        type: "hotels" as const,
        ...markerFlags("hotel", hotel.id),
        label: hotel.name,
        mapLabel: `${hotel.name}, ${hotel.location}, Sri Lanka`,
        detail:
          hotel.summary ??
          `${hotel.level ?? "Stay"} in ${hotel.location}${
            hotel.pricePerNight
              ? ` · ${hotel.pricePerNight.currency} ${hotel.pricePerNight.amount}/night`
              : ""
          }`,
        href: `/stays/${hotel.id}`,
        ...locationFromDestination(hotel.destinationId),
      })),
      ...data.events.map((event) => ({
        id: event.id,
        type: "events" as const,
        ...markerFlags("event", event.id),
        label: event.title,
        mapLabel: `${event.title}, ${event.location}, Sri Lanka`,
        detail: event.summary ?? "Event details unavailable",
        href: `/discover?tab=events&q=${encodeURIComponent(event.title)}`,
        ...locationFromDestination(event.destinationId),
      })),
      ...data.alerts.map((alert) => ({
        id: alert.id,
        type: "alerts" as const,
        label: alert.title,
        mapLabel: alert.location,
        detail: alert.recommendedAction,
      })),
      ...data.trips.flatMap((trip) =>
        tripMapPoints(trip, data.destinations).map((point, index) => ({
          id: `trip-${trip.id}-${point.id}-${index}`,
          type: "trips" as const,
          label: point.label,
          mapLabel: point.label,
          detail: `${trip.name} · ${trip.status} trip location`,
          href: `/trips/${trip.id}`,
          addedToTrip: true,
          lat: point.lat,
          lng: point.lng,
        })),
      ),
    ];
  }, [data]);

  const visible = markers.filter((marker) => activeTypes.includes(marker.type));
  const viewedMarkers = viewedMarkerIds
    .map((id) => markers.find((marker) => marker.id === id))
    .filter((marker): marker is Marker => Boolean(marker));
  const addedMarkers = markers.filter(
    (marker) => marker.addedToTrip || marker.saved,
  );

  useEffect(() => {
    if (!visible.length) {
      setSelected(undefined);
      return;
    }
    const refreshedSelection = selected
      ? visible.find((marker) => marker.id === selected.id)
      : undefined;
    if (!refreshedSelection) {
      setSelected(visible[0]);
      return;
    }
    if (refreshedSelection !== selected) {
      setSelected(refreshedSelection);
    }
  }, [selected, visible]);

  useEffect(() => {
    // Viewed locations are intentionally session-local UI state; persisting
    // travel intent should happen through Save or Add to trip instead.
    if (!selected) return;
    setViewedMarkerIds((current) =>
      current.includes(selected.id)
        ? current
        : [selected.id, ...current].slice(0, 8),
    );
  }, [selected]);

  function toggle(type: Marker["type"]) {
    setActiveTypes((current) =>
      current.includes(type)
        ? current.filter((item) => item !== type)
        : [...current, type],
    );
  }

  return (
    <>
      <AppTopbar title="Interactive Map" />
      <div className="grid gap-6 px-4 pb-8 lg:grid-cols-[1fr_360px] lg:px-8">
        <section className="rounded-2xl border border-border bg-card p-4 shadow-card">
          <div className="mb-4 flex flex-wrap gap-2">
            {Object.keys(typeIcon).map((type) => (
              <Button
                key={type}
                variant={
                  activeTypes.includes(type as Marker["type"])
                    ? "default"
                    : "outline"
                }
                size="sm"
                onClick={() => toggle(type as Marker["type"])}
              >
                {type}
              </Button>
            ))}
          </div>
          <StaticMap
            title="Sri Lanka discovery map"
            points={visible.map((marker) => ({
              id: marker.id,
              label: marker.mapLabel ?? marker.label,
              detail: marker.detail,
              lat: marker.lat,
              lng: marker.lng,
            }))}
            imageClassName="min-h-[620px]"
            width={1100}
            height={720}
          />
        </section>
        <aside className="space-y-4">
          <div className="rounded-xl border border-border bg-card p-5 shadow-card">
            <h2 className="font-bold">Place details</h2>
            {selected ? (
              <SelectedPlaceDetails
                selected={selected}
                viewed={viewedMarkerIds.includes(selected.id)}
              />
            ) : (
              <p className="mt-3 text-sm text-muted-foreground">
                Select a visible location to view actions.
              </p>
            )}
          </div>
          <div className="rounded-xl border border-border bg-card p-5 shadow-card">
            <h2 className="font-bold">Nearby results</h2>
            <div className="mt-3 space-y-2">
              {visible.slice(0, 8).map((marker) => (
                <button
                  key={marker.id}
                  type="button"
                  onClick={() => setSelected(marker)}
                  className={`w-full rounded-lg p-3 text-left text-sm transition-colors ${
                    selected?.id === marker.id
                      ? "bg-primary-soft text-primary"
                      : "bg-muted hover:bg-primary-soft"
                  }`}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="line-clamp-1">{marker.label}</span>
                    {marker.addedToTrip ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0" />
                    ) : null}
                  </span>
                </button>
              ))}
            </div>
          </div>
          <MarkerList
            title="Added / saved locations"
            empty="Use Add to trip or Save to collect map locations here."
            markers={addedMarkers}
            selectedId={selected?.id}
            onSelect={setSelected}
          />
          <MarkerList
            title="Viewed locations"
            empty="Click places on the map list to build your viewed history."
            markers={viewedMarkers}
            selectedId={selected?.id}
            onSelect={setSelected}
            icon="viewed"
          />
        </aside>
      </div>
    </>
  );
}

function SelectedPlaceDetails({
  selected,
  viewed,
}: {
  selected: Marker;
  viewed: boolean;
}) {
  const routeUrl = routePreviewUrl(selected);
  return (
    <div className="mt-3">
      <div className="flex flex-wrap gap-2">
        <Badge>{selected.type}</Badge>
        {selected.saved ? <Badge variant="outline">saved</Badge> : null}
        {selected.addedToTrip ? (
          <Badge variant="outline">added to trip</Badge>
        ) : null}
        {viewed ? <Badge variant="secondary">viewed</Badge> : null}
      </div>
      <h3 className="mt-2 text-lg font-bold">{selected.label}</h3>
      <p className="mt-1 text-sm text-muted-foreground">{selected.detail}</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button asChild size="sm">
          <a href={routeUrl} target="_blank" rel="noreferrer">
            <RouteIcon /> Route preview
          </a>
        </Button>
        {selected.href ? (
          <Button asChild size="sm" variant="outline">
            <a href={selected.href}>View details</a>
          </Button>
        ) : null}
        {selected.itemType && selected.itemId ? (
          <AddToTripButton
            itemType={selected.itemType}
            itemId={selected.itemId}
            defaultAdded={selected.addedToTrip}
          />
        ) : null}
      </div>
    </div>
  );
}

/**
 * Small reusable list for derived marker groups such as viewed or added items.
 */
function MarkerList({
  title,
  empty,
  markers,
  selectedId,
  onSelect,
  icon,
}: {
  title: string;
  empty: string;
  markers: Marker[];
  selectedId?: string;
  onSelect: (marker: Marker) => void;
  icon?: "viewed";
}) {
  return (
    <div className="rounded-xl border border-border bg-card p-5 shadow-card">
      <h2 className="font-bold">{title}</h2>
      {markers.length ? (
        <div className="mt-3 space-y-2">
          {markers.slice(0, 6).map((marker) => {
            const Icon = icon === "viewed" ? Eye : CheckCircle2;
            return (
              <button
                key={`${title}-${marker.id}`}
                type="button"
                onClick={() => onSelect(marker)}
                className={`w-full rounded-lg p-3 text-left text-sm transition-colors ${
                  selectedId === marker.id
                    ? "bg-primary-soft text-primary"
                    : "bg-muted hover:bg-primary-soft"
                }`}
              >
                <span className="flex items-center gap-2">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="min-w-0">
                    <span className="block line-clamp-1 font-semibold">
                      {marker.label}
                    </span>
                    <span className="block text-xs text-muted-foreground">
                      {marker.type}
                    </span>
                  </span>
                </span>
              </button>
            );
          })}
        </div>
      ) : (
        <p className="mt-3 text-sm text-muted-foreground">{empty}</p>
      )}
    </div>
  );
}

function routePreviewUrl(marker: Marker) {
  // Prefer coordinates when available. Label-only points still open a Google
  // Maps route by using the geocodable map label generated above.
  const destination =
    marker.lat != null && marker.lng != null
      ? `${marker.lat},${marker.lng}`
      : (marker.mapLabel ?? `${marker.label}, Sri Lanka`);
  const params = new URLSearchParams({
    api: "1",
    destination,
    travelmode: "driving",
  });
  return `https://www.google.com/maps/dir/?${params.toString()}`;
}

function markerKey(itemType: SavedItem["itemType"], itemId: string) {
  return `${itemType}:${itemId}`;
}
