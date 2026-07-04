import type {
  Destination,
  Event,
  Experience,
  Hotel,
  Restaurant,
  TravelAlert,
  Trip,
} from "@/domain/tourism";

const includes = (value: string, query?: string) =>
  !query || value.toLowerCase().includes(query.toLowerCase());

export type DestinationFilters = {
  query?: string;
  province?: string;
  category?: string;
  budget?: string;
  season?: string;
  activity?: string;
};

export function filterDestinations(
  destinations: Destination[],
  filters: DestinationFilters,
) {
  return destinations.filter((destination) => {
    const haystack = `${destination.name} ${destination.region} ${destination.summary ?? ""} ${destination.activities.join(" ")}`;
    return (
      includes(haystack, filters.query) &&
      (!filters.province || destination.province === filters.province) &&
      (!filters.category || destination.category === filters.category) &&
      (!filters.budget || destination.budgetLevel === filters.budget) &&
      (!filters.season || destination.season?.includes(filters.season)) &&
      (!filters.activity || destination.activities.includes(filters.activity))
    );
  });
}

export type ExperienceFilters = {
  query?: string;
  category?: string;
  difficulty?: string;
  weatherDependency?: string;
};

export function filterExperiences(
  experiences: Experience[],
  filters: ExperienceFilters,
) {
  return experiences.filter((experience) => {
    const haystack = `${experience.title} ${experience.category} ${experience.description ?? ""}`;
    return (
      includes(haystack, filters.query) &&
      (!filters.category || experience.category === filters.category) &&
      (!filters.difficulty || experience.difficulty === filters.difficulty) &&
      (!filters.weatherDependency ||
        experience.weatherDependency === filters.weatherDependency)
    );
  });
}

export type RestaurantFilters = {
  query?: string;
  cuisine?: string;
  dietary?: string;
  priceRange?: string;
  openNow?: boolean;
  minRating?: number;
};

export function filterRestaurants(
  restaurants: Restaurant[],
  filters: RestaurantFilters,
) {
  return restaurants.filter((restaurant) => {
    const haystack = `${restaurant.name} ${restaurant.location} ${restaurant.summary ?? ""} ${restaurant.cuisine.join(" ")}`;
    return (
      includes(haystack, filters.query) &&
      (!filters.cuisine || restaurant.cuisine.includes(filters.cuisine)) &&
      (!filters.dietary || restaurant.dietary.includes(filters.dietary)) &&
      (!filters.priceRange || restaurant.priceRange === filters.priceRange) &&
      (filters.openNow == null || restaurant.isOpenNow === filters.openNow) &&
      (!filters.minRating ||
        (restaurant.rating != null && restaurant.rating >= filters.minRating))
    );
  });
}

export type EventFilters = {
  query?: string;
  location?: string;
  category?: string;
  from?: string;
  view?: "list" | "calendar";
};

export function filterEvents(events: Event[], filters: EventFilters) {
  return events.filter((event) => {
    const haystack = `${event.title} ${event.location} ${event.summary ?? ""}`;
    return (
      includes(haystack, filters.query) &&
      (!filters.location || includes(event.location, filters.location)) &&
      (!filters.category || event.category === filters.category) &&
      (!filters.from ||
        (event.startsAt != null && event.startsAt >= filters.from))
    );
  });
}

export type HotelFilters = {
  query?: string;
  destinationId?: string;
  level?: string;
  facility?: string;
  minRating?: number;
  maxPrice?: number;
};

export function filterHotels(hotels: Hotel[], filters: HotelFilters) {
  return hotels.filter((hotel) => {
    const haystack = `${hotel.name} ${hotel.location} ${hotel.summary ?? ""} ${hotel.facilities.join(" ")}`;
    return (
      includes(haystack, filters.query) &&
      (!filters.destinationId ||
        hotel.destinationId === filters.destinationId) &&
      (!filters.level || hotel.level === filters.level) &&
      (!filters.facility || hotel.facilities.includes(filters.facility)) &&
      (!filters.minRating ||
        (hotel.rating != null && hotel.rating >= filters.minRating)) &&
      (!filters.maxPrice ||
        (hotel.pricePerNight != null &&
          hotel.pricePerNight.amount <= filters.maxPrice))
    );
  });
}

export function filterTrips(trips: Trip[], status?: Trip["status"]) {
  return status ? trips.filter((trip) => trip.status === status) : trips;
}

export function filterAlerts(
  alerts: TravelAlert[],
  filters: { severity?: string; location?: string; category?: string },
) {
  return alerts.filter(
    (alert) =>
      (!filters.severity || alert.severity === filters.severity) &&
      (!filters.category || alert.category === filters.category) &&
      includes(alert.location, filters.location),
  );
}
