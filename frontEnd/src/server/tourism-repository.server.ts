import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  type ActivityFeedback,
  DEMO_USER_ID,
  type Review,
  type SavedItem,
  type Trip,
  type UserProfile,
} from "@/domain/tourism";
import { tourismApi } from "@/server/tourism-api.server";
import { filterAlerts, filterTrips } from "@/services/tourism-filters";
import {
  saveItemInList,
  setTripActivityStatusInList,
  unsaveItemFromList,
} from "@/services/tourism-state";

type Store = {
  activityFeedback: ActivityFeedback[];
  savedItems: SavedItem[];
  trips: Trip[];
  reviews: Review[];
};

const demoUser: UserProfile = {
  id: DEMO_USER_ID,
  name: "Demo traveller",
  homeCountry: "Sri Lanka",
  preferredCurrency: "USD",
  dietaryPreferences: [],
  mobilityRequirements: [],
};

const rootDir = dirname(dirname(fileURLToPath(import.meta.url)));
const storePath = join(rootDir, "..", ".tanstack", "tourism-store.json");

const initialStore = (): Store => ({
  activityFeedback: [],
  savedItems: [],
  trips: [],
  reviews: [],
});

async function readStore(): Promise<Store> {
  try {
    const raw = await readFile(storePath, "utf8");
    const parsed = JSON.parse(raw) as Partial<Store>;
    return {
      activityFeedback: parsed.activityFeedback ?? [],
      savedItems: parsed.savedItems ?? [],
      trips: parsed.trips ?? [],
      reviews: parsed.reviews ?? [],
    };
  } catch {
    const store = initialStore();
    await writeStore(store);
    return store;
  }
}

async function writeStore(store: Store) {
  await mkdir(dirname(storePath), { recursive: true });
  await writeFile(storePath, JSON.stringify(store, null, 2), "utf8");
}

const now = () => new Date().toISOString();

export const tourismRepository = {
  getUser: async () => demoUser,
  listDestinations: tourismApi.getDestinations,
  getDestinationBySlug: tourismApi.getDestinationBySlug,
  listExperiences: tourismApi.getExperiences,
  getExperience: tourismApi.getExperience,
  listRestaurants: tourismApi.getRestaurants,
  listEvents: tourismApi.getEvents,
  listHotels: tourismApi.getHotels,
  getHotel: tourismApi.getHotel,
  getDiscoveryItemDetails: tourismApi.getDiscoveryItemDetails,
  listAlerts: async (
    filters: { severity?: string; location?: string; category?: string } = {},
  ) => filterAlerts([], filters),
  getSavedItems: async (userId = DEMO_USER_ID) => {
    const store = await readStore();
    return store.savedItems.filter((item) => item.userId === userId);
  },
  saveItem: async (
    input: Pick<SavedItem, "itemType" | "itemId">,
    userId = DEMO_USER_ID,
  ) => {
    const store = await readStore();
    const result = saveItemInList(store.savedItems, input, userId, now());
    if (result.changed) {
      store.savedItems = result.savedItems;
      await writeStore(store);
    }
    return result.item;
  },
  unsaveItem: async (
    input: Pick<SavedItem, "itemType" | "itemId">,
    userId = DEMO_USER_ID,
  ) => {
    const store = await readStore();
    const result = unsaveItemFromList(store.savedItems, input, userId);
    if (result.removed) {
      store.savedItems = result.savedItems;
      await writeStore(store);
    }
    return { removed: result.removed };
  },
  addItemToTrip: async (
    input: Pick<SavedItem, "itemType" | "itemId">,
    userId = DEMO_USER_ID,
  ) => {
    const store = await readStore();
    let trip = store.trips.find(
      (candidate) =>
        candidate.userId === userId && candidate.status === "draft",
    );

    if (!trip) {
      trip = {
        id: `trip-draft-${Date.now()}`,
        userId,
        name: "Draft saved travel ideas",
        status: "draft",
        travellerCount: 1,
        destinationIds: [],
        budget: {
          planned: { amount: 0, currency: "USD" },
          spent: { amount: 0, currency: "USD" },
        },
        riskState: "low",
        transportSummary: "Transport not planned yet.",
        hotelSummary: "Accommodation not planned yet.",
        notes: ["Created from Add to trip."],
        itinerary: [],
        savedItemIds: [],
      };
      store.trips.unshift(trip);
    }

    if (!trip.savedItemIds.includes(input.itemId)) {
      trip.savedItemIds.unshift(input.itemId);
    }
    if (
      input.itemType === "destination" &&
      !trip.destinationIds.includes(input.itemId)
    ) {
      trip.destinationIds.unshift(input.itemId);
    }

    const saved = saveItemInList(store.savedItems, input, userId, now());
    store.savedItems = saved.savedItems;
    await writeStore(store);
    return trip;
  },
  listTrips: async (status?: Trip["status"], userId = DEMO_USER_ID) => {
    const store = await readStore();
    return filterTrips(
      store.trips.filter((trip) => trip.userId === userId),
      status,
    );
  },
  getTrip: async (tripId: string, userId = DEMO_USER_ID) => {
    const store = await readStore();
    return store.trips.find(
      (trip) => trip.userId === userId && trip.id === tripId,
    );
  },
  createTrip: async (
    input: {
      name: string;
      startsAt?: string;
      endsAt?: string;
      travellerCount: number;
      destinationIds: string[];
      plannedBudget: number;
      currency: Trip["budget"]["planned"]["currency"];
      itinerary: {
        dayNumber: number;
        title: string;
        date?: string;
        destinations: string[];
        activities: string[];
        transport: string[];
        hotelArea?: string;
        mealSuggestions: string[];
        estimatedCost: Trip["budget"]["planned"];
        riskNotes: string[];
      }[];
    },
    userId = DEMO_USER_ID,
  ) => {
    const store = await readStore();
    const tripId = `trip-${Date.now()}`;
    const trip: Trip = {
      id: tripId,
      userId,
      name: input.name,
      status: input.startsAt ? "upcoming" : "draft",
      startsAt: input.startsAt,
      endsAt: input.endsAt,
      travellerCount: input.travellerCount,
      destinationIds: input.destinationIds,
      budget: {
        planned: { amount: input.plannedBudget, currency: input.currency },
        spent: { amount: 0, currency: input.currency },
      },
      riskState: "low",
      transportSummary:
        Array.from(
          new Set(input.itinerary.flatMap((day) => day.transport)),
        ).join(", ") || "Transport details unavailable.",
      hotelSummary:
        Array.from(
          new Set(input.itinerary.map((day) => day.hotelArea).filter(Boolean)),
        ).join(", ") || "Accommodation areas unavailable.",
      notes: [
        "Created from a validated multi-agent planning result.",
        "Activity-level costs are unavailable; day and trip estimates remain authoritative.",
      ],
      itinerary: input.itinerary.map((day) => ({
        id: `${tripId}-day-${day.dayNumber}`,
        dayNumber: day.dayNumber,
        date: day.date ?? "Date not set",
        title: day.title,
        destinationIds: day.destinations.map(slugify),
        riskNotes: day.riskNotes,
        estimatedCost: day.estimatedCost,
        hotelArea: day.hotelArea,
        mealSuggestions: day.mealSuggestions,
        activities: day.activities.map((title, index) => ({
          id: `${tripId}-day-${day.dayNumber}-activity-${index + 1}`,
          title,
          type: "experience" as const,
          startsAt: "Flexible",
          endsAt: "Flexible",
          location: day.destinations[0],
          cost: { amount: 0, currency: day.estimatedCost.currency },
          transport: day.transport.join(", ") || undefined,
          notes: "Included in the authoritative day-level estimate.",
          riskLevel: day.riskNotes.length
            ? ("medium" as const)
            : ("low" as const),
          status: "planned" as const,
        })),
      })),
      savedItemIds: [],
    };
    store.trips.unshift(trip);
    await writeStore(store);
    return trip;
  },
  updateItineraryOrder: async (
    tripId: string,
    dayId: string,
    activityIds: string[],
    userId = DEMO_USER_ID,
  ) => {
    const store = await readStore();
    const trip = store.trips.find(
      (candidate) => candidate.userId === userId && candidate.id === tripId,
    );
    if (!trip || trip.status === "previous") return undefined;
    const day = trip.itinerary.find((candidate) => candidate.id === dayId);
    if (!day) return undefined;
    const byId = new Map(
      day.activities.map((activity) => [activity.id, activity]),
    );
    if (activityIds.some((id) => !byId.has(id))) return undefined;
    day.activities = activityIds.map((id) => byId.get(id)!);
    await writeStore(store);
    return trip;
  },
  setActivityStatus: async (
    tripId: string,
    activityId: string,
    status: "completed" | "skipped",
    userId = DEMO_USER_ID,
  ) => {
    const store = await readStore();
    const result = setTripActivityStatusInList(
      store.trips,
      tripId,
      activityId,
      status,
      userId,
    );
    if (!result.changed) return undefined;
    store.trips = result.trips;
    await writeStore(store);
    return result.trip;
  },
  applyItineraryUpdate: async (
    tripId: string,
    dayId: string,
    update: {
      updateSummary: string;
      day: {
        title: string;
        activities: string[];
        transport: string[];
        hotelArea?: string;
        mealSuggestions: string[];
        estimatedCost: Trip["budget"]["planned"];
        riskNotes: string[];
      };
    },
    userId = DEMO_USER_ID,
  ) => {
    const store = await readStore();
    const trip = store.trips.find(
      (candidate) => candidate.userId === userId && candidate.id === tripId,
    );
    if (!trip || trip.status === "previous") return undefined;
    const day = trip.itinerary.find((candidate) => candidate.id === dayId);
    if (!day) return undefined;
    day.title = update.day.title;
    day.riskNotes = update.day.riskNotes;
    day.estimatedCost = update.day.estimatedCost;
    day.hotelArea = update.day.hotelArea;
    day.mealSuggestions = update.day.mealSuggestions;
    day.activities = update.day.activities.map((title, index) => ({
      id: `${day.id}-replan-${Date.now()}-${index + 1}`,
      title,
      type: "experience" as const,
      startsAt: "Flexible",
      endsAt: "Flexible",
      location: day.title,
      cost: { amount: 0, currency: update.day.estimatedCost.currency },
      transport: update.day.transport.join(", ") || undefined,
      notes: "Inserted from a proactive replanning proposal.",
      riskLevel: update.day.riskNotes.length
        ? ("medium" as const)
        : ("low" as const),
      status: "planned" as const,
    }));
    trip.riskState = update.day.riskNotes.length ? "watch" : trip.riskState;
    trip.notes.unshift(update.updateSummary);
    await writeStore(store);
    return trip;
  },
  recordActivityFeedback: async (
    input: Pick<
      ActivityFeedback,
      "tripId" | "activityId" | "rating" | "starRating" | "reason" | "sentiment"
    >,
    userId = DEMO_USER_ID,
  ) => {
    const store = await readStore();
    const trip = store.trips.find(
      (candidate) =>
        candidate.userId === userId && candidate.id === input.tripId,
    );
    const activity = trip?.itinerary
      .flatMap((day) => day.activities)
      .find((candidate) => candidate.id === input.activityId);
    if (!trip || !activity) return undefined;
    const feedback: ActivityFeedback = {
      id: `feedback-${Date.now()}`,
      tripId: trip.id,
      activityId: activity.id,
      activityTitle: activity.title,
      rating: input.rating,
      starRating: input.starRating,
      reason: input.reason,
      sentiment: input.sentiment,
      createdAt: now(),
    };
    store.activityFeedback.unshift(feedback);
    trip.notes.unshift(
      `Feedback for ${activity.title}: ${input.starRating}/5 ? ${input.reason}`,
    );
    await writeStore(store);
    return feedback;
  },
  listReviews: async (
    filters: { targetType?: Review["targetType"]; targetId?: string } = {},
  ) => {
    const store = await readStore();
    return store.reviews.filter(
      (review) =>
        (!filters.targetType || review.targetType === filters.targetType) &&
        (!filters.targetId || review.targetId === filters.targetId),
    );
  },
  createReview: async (
    input: Pick<
      Review,
      "targetType" | "targetId" | "rating" | "title" | "body"
    >,
    userId = DEMO_USER_ID,
  ) => {
    const store = await readStore();
    const review: Review = {
      id: `rev-${Date.now()}`,
      userId,
      authorName: demoUser.name,
      photos: [],
      createdAt: now(),
      helpfulCount: 0,
      reported: false,
      ...input,
    };
    store.reviews.unshift(review);
    await writeStore(store);
    return review;
  },
};

function slugify(value: string) {
  return value
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}
