import { Link } from "@tanstack/react-router";
import {
  CalendarDays,
  Clock,
  MapPin,
  Navigation,
  Utensils,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type {
  Destination,
  Event,
  Experience,
  Hotel,
  Restaurant,
  SavedItem,
  TravelAlert,
  Trip,
} from "@/domain/tourism";
import { Rating } from "@/components/tourism/rating";
import { SaveButton } from "@/components/tourism/save-button";
import { AddToTripButton } from "@/components/tourism/add-to-trip-button";
import { fallbackImageFor } from "@/lib/fallback-images";

function isSaved(
  savedItems: SavedItem[],
  itemType: SavedItem["itemType"],
  itemId: string,
) {
  return savedItems.some(
    (item) => item.itemType === itemType && item.itemId === itemId,
  );
}

function Media({
  src,
  alt,
  className,
}: {
  src?: string;
  alt: string;
  className: string;
}) {
  if (src) {
    return <img src={src} alt={alt} className={className} loading="lazy" />;
  }
  return (
    <img
      src={fallbackImageFor(alt)}
      alt={`${alt} fallback visual`}
      className={className}
      loading="lazy"
      data-fallback-image="true"
    />
  );
}

function RatingOrEmpty({ value }: { value?: number }) {
  return value ? (
    <Rating value={value} compact />
  ) : (
    <span className="text-xs text-muted-foreground">No reviews yet</span>
  );
}

export function DestinationCard({
  destination,
  savedItems = [],
}: {
  destination: Destination;
  savedItems?: SavedItem[];
}) {
  return (
    <article className="group overflow-hidden rounded-xl border border-border bg-card shadow-card transition-shadow hover:shadow-pop">
      <div className="relative aspect-[4/3] overflow-hidden">
        <Media
          src={destination.image}
          alt={destination.name}
          className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
        />
        <div className="absolute left-3 top-3 flex gap-2">
          <Badge className="bg-white/90 text-primary hover:bg-white">
            {destination.category}
          </Badge>
        </div>
        <div className="absolute right-3 top-3">
          <SaveButton
            compact
            itemType="destination"
            itemId={destination.id}
            saved={isSaved(savedItems, "destination", destination.id)}
          />
        </div>
      </div>
      <div className="p-4">
        <div className="flex items-center justify-between gap-2">
          <p className="flex items-center gap-1 text-xs text-muted-foreground">
            <MapPin className="h-3.5 w-3.5" />
            {destination.region}
          </p>
          <RatingOrEmpty value={destination.rating} />
        </div>
        <h3 className="mt-2 text-lg font-bold">{destination.name}</h3>
        <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">
          {destination.summary ??
            "Summary unavailable from external providers."}
        </p>
        <div className="mt-4 flex items-center justify-between gap-3 border-t border-border pt-3">
          <span className="text-xs text-muted-foreground">
            {destination.suggestedDuration ?? "Duration unavailable"} ·{" "}
            {destination.bestTimeToVisit ?? "Season information unavailable"}
          </span>
          <Button asChild size="sm">
            <Link to="/destinations/$slug" params={{ slug: destination.slug }}>
              Details
            </Link>
          </Button>
        </div>
      </div>
    </article>
  );
}

export function ExperienceCard({
  experience,
  savedItems = [],
}: {
  experience: Experience;
  savedItems?: SavedItem[];
}) {
  return (
    <article className="rounded-xl border border-border bg-card p-4 shadow-card">
      <div className="flex gap-4">
        <Media
          src={experience.image}
          alt={experience.title}
          className="h-24 w-24 shrink-0 rounded-lg object-cover"
        />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div>
              <Badge variant="secondary">{experience.category}</Badge>
              <h3 className="mt-2 font-bold">{experience.title}</h3>
            </div>
            <SaveButton
              compact
              itemType="experience"
              itemId={experience.id}
              saved={isSaved(savedItems, "experience", experience.id)}
            />
          </div>
          <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">
            {experience.description ??
              "Description unavailable from external providers."}
          </p>
          <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">
            <span>{experience.duration ?? "Duration unavailable"}</span>
            <span>{experience.difficulty ?? "Difficulty unavailable"}</span>
            <span>
              Weather {experience.weatherDependency ?? "dependency unavailable"}
            </span>
            <span className="font-semibold text-primary">
              {experience.price
                ? `${experience.price.currency} ${experience.price.amount}`
                : "Price unavailable"}
            </span>
          </div>
        </div>
      </div>
      <div className="mt-4 flex items-center justify-between">
        <RatingOrEmpty value={experience.rating} />
        <div className="flex gap-2">
          <AddToTripButton itemType="experience" itemId={experience.id} />
          <Button asChild size="sm">
            <Link
              to="/experiences/$experienceId"
              params={{ experienceId: experience.id }}
            >
              View
            </Link>
          </Button>
        </div>
      </div>
    </article>
  );
}

export function RestaurantCard({
  restaurant,
  savedItems = [],
}: {
  restaurant: Restaurant;
  savedItems?: SavedItem[];
}) {
  return (
    <article className="rounded-xl border border-border bg-card p-4 shadow-card">
      <div className="flex items-start gap-4">
        <Media
          src={restaurant.image}
          alt={restaurant.name}
          className="h-20 w-20 rounded-lg object-cover"
        />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h3 className="font-bold">{restaurant.name}</h3>
              <p className="mt-1 flex items-center gap-1 text-xs text-muted-foreground">
                <Utensils className="h-3.5 w-3.5" />
                {restaurant.cuisine.length
                  ? restaurant.cuisine.join(", ")
                  : "Cuisine unavailable"}{" "}
                · {restaurant.priceRange ?? "Price unavailable"}
              </p>
            </div>
            <SaveButton
              compact
              itemType="restaurant"
              itemId={restaurant.id}
              saved={isSaved(savedItems, "restaurant", restaurant.id)}
            />
          </div>
          <p className="mt-2 line-clamp-2 text-sm text-muted-foreground">
            {restaurant.summary ??
              "Summary unavailable from external providers."}
          </p>
          <div className="mt-3 flex items-center justify-between">
            <span
              className={
                restaurant.isOpenNow === true
                  ? "text-xs font-semibold text-emerald-600"
                  : "text-xs font-semibold text-muted-foreground"
              }
            >
              {restaurant.isOpenNow == null
                ? restaurant.openingHours
                  ? `Hours: ${restaurant.openingHours}`
                  : "Opening hours unavailable"
                : restaurant.isOpenNow
                  ? "Open now"
                  : "Closed now"}
            </span>
            <RatingOrEmpty value={restaurant.rating} />
          </div>
        </div>
      </div>
      <AddToTripButton
        className="mt-4 w-full"
        itemType="restaurant"
        itemId={restaurant.id}
      />
    </article>
  );
}

export function EventCard({
  event,
  savedItems = [],
}: {
  event: Event;
  savedItems?: SavedItem[];
}) {
  return (
    <article className="rounded-xl border border-border bg-card p-4 shadow-card">
      <div className="flex gap-4">
        <Media
          src={event.image}
          alt={event.title}
          className="h-24 w-24 rounded-lg object-cover"
        />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div>
              <Badge variant="secondary">{event.category}</Badge>
              <h3 className="mt-2 font-bold">{event.title}</h3>
            </div>
            <SaveButton
              compact
              itemType="event"
              itemId={event.id}
              saved={isSaved(savedItems, "event", event.id)}
            />
          </div>
          <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">
            {event.summary ??
              "Event details unavailable from external providers."}
          </p>
          <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1">
              <CalendarDays className="h-3.5 w-3.5" />
              {event.startsAt ?? "Date unavailable"}
            </span>
            <span>Crowd {event.crowdLevel ?? "unavailable"}</span>
            <span>Travel impact {event.travelImpact ?? "unavailable"}</span>
          </div>
        </div>
      </div>
      <AddToTripButton
        className="mt-4 w-full"
        itemType="event"
        itemId={event.id}
      />
    </article>
  );
}

export function HotelCard({
  hotel,
  savedItems = [],
}: {
  hotel: Hotel;
  savedItems?: SavedItem[];
}) {
  return (
    <article className="overflow-hidden rounded-xl border border-border bg-card shadow-card">
      <Media
        src={hotel.image}
        alt={hotel.name}
        className="aspect-[16/9] w-full object-cover"
      />
      <div className="p-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <Badge variant="secondary">{hotel.level ?? "Stay"}</Badge>
            <h3 className="mt-2 font-bold">{hotel.name}</h3>
          </div>
          <SaveButton
            compact
            itemType="hotel"
            itemId={hotel.id}
            saved={isSaved(savedItems, "hotel", hotel.id)}
          />
        </div>
        <p className="mt-1 text-sm text-muted-foreground">
          {hotel.summary ?? "Summary unavailable from external providers."}
        </p>
        <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">
          {hotel.facilities.slice(0, 3).map((facility) => (
            <span key={facility} className="rounded-md bg-muted px-2 py-1">
              {facility}
            </span>
          ))}
        </div>
        <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
          <span className="text-sm font-semibold text-primary">
            {hotel.pricePerNight
              ? `${hotel.pricePerNight.currency} ${hotel.pricePerNight.amount}/night`
              : "Price unavailable"}
          </span>
          <Button size="sm" variant="outline">
            Compare
          </Button>
        </div>
      </div>
    </article>
  );
}

export function TripCard({ trip }: { trip: Trip }) {
  return (
    <article className="rounded-xl border border-border bg-card p-4 shadow-card">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <Badge
            variant={
              trip.riskState === "high"
                ? "destructive"
                : trip.riskState === "watch"
                  ? "secondary"
                  : "outline"
            }
          >
            {trip.status}
          </Badge>
          <h3 className="mt-2 text-lg font-bold">{trip.name}</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            {trip.startsAt ?? "Dates not set"}{" "}
            {trip.endsAt ? `to ${trip.endsAt}` : ""} · {trip.travellerCount}{" "}
            travellers
          </p>
        </div>
        <Button asChild size="sm">
          <Link to="/trips/$tripId" params={{ tripId: trip.id }}>
            View trip
          </Link>
        </Button>
      </div>
      <div className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
        <div className="rounded-lg bg-muted p-3">
          <p className="text-xs text-muted-foreground">Budget</p>
          <p className="font-semibold">
            ${trip.budget.spent.amount} / ${trip.budget.planned.amount}
          </p>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <p className="text-xs text-muted-foreground">Risk</p>
          <p className="font-semibold capitalize">{trip.riskState}</p>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <p className="text-xs text-muted-foreground">Days</p>
          <p className="font-semibold">{trip.itinerary.length || "Draft"}</p>
        </div>
      </div>
    </article>
  );
}

export function AlertCard({ alert }: { alert: TravelAlert }) {
  const tone =
    alert.severity === "critical" || alert.severity === "warning"
      ? "border-destructive/40 bg-destructive/5"
      : "border-border bg-card";
  return (
    <article className={`rounded-xl border p-4 shadow-card ${tone}`}>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap gap-2">
            <Badge
              variant={
                alert.severity === "warning" || alert.severity === "critical"
                  ? "destructive"
                  : "secondary"
              }
            >
              {alert.severity}
            </Badge>
            <Badge variant="outline">{alert.category}</Badge>
            <Badge variant="outline">Mock demonstration data</Badge>
          </div>
          <h3 className="mt-3 font-bold">{alert.title}</h3>
          <p className="mt-1 text-sm text-muted-foreground">{alert.detail}</p>
        </div>
        <p className="text-xs text-muted-foreground">
          {alert.sourceName}
          <br />
          {alert.lastUpdated}
        </p>
      </div>
      <div className="mt-4 grid gap-3 text-sm md:grid-cols-3">
        <p className="flex items-center gap-2">
          <MapPin className="h-4 w-4 text-primary" />
          {alert.location}
        </p>
        <p className="flex items-center gap-2">
          <Navigation className="h-4 w-4 text-primary" />
          {alert.status}
        </p>
        <p className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-primary" />
          {alert.recommendedAction}
        </p>
      </div>
    </article>
  );
}
