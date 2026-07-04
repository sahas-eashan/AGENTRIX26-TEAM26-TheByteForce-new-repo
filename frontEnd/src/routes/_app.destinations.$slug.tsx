import { createFileRoute, Link } from "@tanstack/react-router";
import { Clock, CloudSun, DollarSign, MapPin, ShieldAlert } from "lucide-react";
import { AppTopbar } from "@/components/app-topbar";
import {
  AlertCard,
  DestinationCard,
  HotelCard,
  RestaurantCard,
} from "@/components/tourism/cards";
import { EmptyState } from "@/components/tourism/state";
import { Rating } from "@/components/tourism/rating";
import { SaveButton } from "@/components/tourism/save-button";
import { AddToTripButton } from "@/components/tourism/add-to-trip-button";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Destination } from "@/domain/tourism";
import { StaticMap } from "@/components/tourism/static-map";
import { fallbackImageFor } from "@/lib/fallback-images";
import { destinationPoint } from "@/lib/map-points";
import {
  getDestinationBySlugFn,
  getSavedItemsFn,
  listAlertsFn,
  listDestinationsFn,
  listHotelsFn,
  listRestaurantsFn,
  listReviewsFn,
} from "@/functions/tourism-functions";

export const Route = createFileRoute("/_app/destinations/$slug")({
  loader: async ({ params }) => {
    const destination = await getDestinationBySlugFn({
      data: { slug: params.slug },
    });
    const [destinations, restaurants, hotels, reviews, alerts, savedItems] =
      await Promise.all([
        listDestinationsFn({ data: {} }),
        listRestaurantsFn({ data: {} }),
        listHotelsFn({ data: {} }),
        listReviewsFn({ data: {} }),
        listAlertsFn({ data: {} }),
        getSavedItemsFn(),
      ]);
    return {
      destination,
      destinations,
      restaurants,
      hotels,
      reviews,
      alerts,
      savedItems,
    };
  },
  head: ({ loaderData }) => ({
    meta: [
      {
        title: loaderData?.destination
          ? `${loaderData.destination.name} — Serendib`
          : "Destination — Serendib",
      },
    ],
  }),
  component: DestinationDetails,
});

function DestinationDetails() {
  const {
    destination,
    destinations,
    restaurants,
    hotels,
    reviews,
    alerts,
    savedItems,
  } = Route.useLoaderData();
  if (!destination) {
    return (
      <>
        <AppTopbar title="Destination" />
        <div className="px-4 pb-8 lg:px-8">
          <EmptyState
            title="Destination not found"
            detail="This Sri Lanka destination is not in the local catalogue yet."
          />
        </div>
      </>
    );
  }

  const nearbyDestinations = destinations
    .filter((item) => destination.nearbyDestinationIds.includes(item.id))
    .slice(0, 2);
  const nearbyRestaurants = restaurants
    .filter((item) => destination.nearbyRestaurantIds.includes(item.id))
    .slice(0, 2);
  const nearbyHotels = hotels
    .filter((item) => destination.nearbyHotelIds.includes(item.id))
    .slice(0, 2);
  const destinationReviews = reviews.filter(
    (review) => review.targetId === destination.id,
  );
  const gallery =
    destination.gallery.length || destination.image
      ? destination.gallery.length
        ? destination.gallery
        : [destination.image!]
      : [fallbackImageFor(destination.name)];

  return (
    <>
      <AppTopbar title={destination.name} />
      <div className="px-4 pb-8 lg:px-8">
        <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-card">
          <div className="grid gap-0 lg:grid-cols-[1.2fr_0.8fr]">
            <div className="grid grid-cols-2 gap-2 p-2">
              {gallery.length ? (
                gallery
                  .slice(0, 4)
                  .map((image, index) => (
                    <img
                      key={`${image}-${index}`}
                      src={image}
                      alt={`${destination.name} gallery ${index + 1}`}
                      className={`h-40 w-full rounded-xl object-cover md:h-64 ${index === 0 ? "col-span-2" : ""}`}
                    />
                  ))
              ) : (
                <div className="col-span-2 grid h-80 place-items-center rounded-xl bg-primary-soft text-sm font-semibold text-primary">
                  Image unavailable
                </div>
              )}
            </div>
            <div className="p-6">
              <div className="flex flex-wrap items-center gap-2">
                <Badge>{destination.category}</Badge>
                {destination.rating ? (
                  <Rating value={destination.rating} />
                ) : (
                  <span className="text-sm text-muted-foreground">
                    No reviews yet
                  </span>
                )}
              </div>
              <h1 className="mt-4 text-3xl font-bold tracking-tight">
                {destination.name}
              </h1>
              <p className="mt-3 text-sm leading-6 text-muted-foreground">
                {destination.description ??
                  destination.summary ??
                  "Description unavailable from external providers."}
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                <SaveButton
                  itemType="destination"
                  itemId={destination.id}
                  saved={savedItems.some(
                    (item) =>
                      item.itemType === "destination" &&
                      item.itemId === destination.id,
                  )}
                />
                <AddToTripButton
                  itemType="destination"
                  itemId={destination.id}
                />
                <Button asChild variant="ghost">
                  <Link to="/planner">Ask AI planner</Link>
                </Button>
              </div>
            </div>
          </div>
        </section>

        <div className="mt-6 grid gap-6 xl:grid-cols-[1fr_360px]">
          <div className="space-y-6">
            <InfoGrid destination={destination} />

            <section className="rounded-xl border border-border bg-card p-5 shadow-card">
              <h2 className="text-lg font-bold">Cultural guidance</h2>
              <ul className="mt-3 grid gap-2 text-sm text-muted-foreground">
                {destination.culturalGuidance.map((item) => (
                  <li key={item}>{item}</li>
                ))}
                {!destination.culturalGuidance.length ? (
                  <li>
                    Cultural guidance unavailable from external providers.
                  </li>
                ) : null}
              </ul>
            </section>

            <section className="rounded-xl border border-border bg-card p-5 shadow-card">
              <h2 className="text-lg font-bold">Risk information</h2>
              <ul className="mt-3 grid gap-2 text-sm text-muted-foreground">
                {destination.riskInfo.map((item) => (
                  <li key={item}>{item}</li>
                ))}
                {!destination.riskInfo.length ? (
                  <li>Risk information unavailable from external providers.</li>
                ) : null}
              </ul>
            </section>

            <section>
              <h2 className="mb-3 text-lg font-bold">Nearby attractions</h2>
              <div className="grid gap-4 md:grid-cols-2">
                {(nearbyDestinations.length
                  ? nearbyDestinations
                  : destinations
                      .filter((item) => item.id !== destination.id)
                      .slice(0, 2)
                ).map((item) => (
                  <DestinationCard
                    key={item.id}
                    destination={item}
                    savedItems={savedItems}
                  />
                ))}
              </div>
            </section>

            <section>
              <h2 className="mb-3 text-lg font-bold">
                Nearby restaurants and stays
              </h2>
              <div className="grid gap-4 lg:grid-cols-2">
                {nearbyRestaurants.map((item) => (
                  <RestaurantCard
                    key={item.id}
                    restaurant={item}
                    savedItems={savedItems}
                  />
                ))}
                {nearbyHotels.map((item) => (
                  <HotelCard
                    key={item.id}
                    hotel={item}
                    savedItems={savedItems}
                  />
                ))}
              </div>
            </section>

            <section className="rounded-xl border border-border bg-card p-5 shadow-card">
              <h2 className="text-lg font-bold">Reviews</h2>
              <div className="mt-3 grid gap-3">
                {destinationReviews.length ? (
                  destinationReviews.map((review) => (
                    <div key={review.id} className="rounded-lg bg-muted p-3">
                      <Rating value={review.rating} compact />
                      <p className="mt-2 font-semibold">{review.title}</p>
                      <p className="mt-1 text-sm text-muted-foreground">
                        {review.body}
                      </p>
                    </div>
                  ))
                ) : (
                  <EmptyState
                    title="No reviews yet"
                    detail="Community reviews for this place will appear here."
                  />
                )}
              </div>
            </section>
          </div>

          <aside className="space-y-6">
            <section className="rounded-xl border border-border bg-card p-5 shadow-card">
              <h2 className="text-lg font-bold">Location preview</h2>
              <StaticMap
                title={`${destination.name} location`}
                points={[destinationPoint(destination)]}
                className="mt-3"
                imageClassName="aspect-[4/3]"
                width={640}
                height={480}
                showList={false}
              />
              <p className="mt-2 flex items-center gap-1 text-xs text-muted-foreground">
                <MapPin className="h-3.5 w-3.5" />
                {destination.location.lat.toFixed(3)},{" "}
                {destination.location.lng.toFixed(3)}
              </p>
            </section>
            {alerts.slice(0, 2).map((alert) => (
              <AlertCard key={alert.id} alert={alert} />
            ))}
          </aside>
        </div>
      </div>
    </>
  );
}

function InfoGrid({ destination }: { destination: Destination }) {
  const items = [
    {
      icon: CloudSun,
      label: "Current weather",
      value: destination.weather
        ? `${destination.weather.condition}${destination.weather.temperatureC != null ? `, ${destination.weather.temperatureC}C` : ""}${destination.weather.rainChance != null ? `, ${destination.weather.rainChance} rain` : ""}`
        : "Weather unavailable",
    },
    {
      icon: Clock,
      label: "Best time",
      value: destination.bestTimeToVisit ?? "Season information unavailable",
    },
    {
      icon: DollarSign,
      label: "Fee",
      value: destination.entranceFee
        ? `${destination.entranceFee.currency} ${destination.entranceFee.amount}`
        : "Entrance fee unavailable",
    },
    {
      icon: ShieldAlert,
      label: "Opening and duration",
      value: `${destination.openingHours ?? "Opening hours unavailable"} · ${destination.suggestedDuration ?? "Duration unavailable"}`,
    },
  ];
  return (
    <section className="grid gap-3 md:grid-cols-2">
      {items.map(({ icon: Icon, label, value }) => (
        <div
          key={label}
          className="rounded-xl border border-border bg-card p-4 shadow-card"
        >
          <Icon className="h-5 w-5 text-primary" />
          <p className="mt-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            {label}
          </p>
          <p className="mt-1 text-sm font-semibold">{value}</p>
        </div>
      ))}
    </section>
  );
}
