import assert from "node:assert/strict";
import test from "node:test";
import type { Destination, Trip } from "@/domain/tourism";
import {
  plannerRequestSchema,
  savedItemInputSchema,
} from "@/functions/tourism-validation";
import { discoverSearchSchema } from "@/routes/_app.discover";
import { tripStatusSearchSchema } from "@/routes/_app.trips";
import { filterDestinations, filterTrips } from "@/services/tourism-filters";
import {
  saveItemInList,
  setTripActivityStatusInList,
  unsaveItemFromList,
} from "@/services/tourism-state";

const destination = (overrides: Partial<Destination>): Destination => ({
  id: "dest-test",
  slug: "test-destination",
  name: "Test Destination",
  province: "Central Province",
  region: "Hill Country",
  category: "Nature",
  activities: ["tea", "hiking"],
  budgetLevel: "mid",
  season: ["Jan-Apr"],
  bestTimeToVisit: "January to April",
  suggestedDuration: "1 day",
  openingHours: "Open access",
  entranceFee: { amount: 0, currency: "USD" },
  rating: 4.5,
  image: "/placeholder.jpg",
  gallery: [],
  summary: "Tea trails and viewpoints",
  description: "A realistic local destination fixture.",
  culturalGuidance: [],
  riskInfo: [],
  weather: { condition: "Misty", temperatureC: 20, rainChance: 45 },
  location: { lat: 7, lng: 80 },
  nearbyDestinationIds: [],
  nearbyRestaurantIds: [],
  nearbyHotelIds: [],
  ...overrides,
});

const trip = (overrides: Partial<Trip>): Trip => ({
  id: "trip-current",
  userId: "demo-user",
  name: "Current Trip",
  status: "current",
  startsAt: "2026-06-21",
  endsAt: "2026-06-22",
  travellerCount: 2,
  destinationIds: ["dest-test"],
  budget: {
    planned: { amount: 500, currency: "USD" },
    spent: { amount: 100, currency: "USD" },
  },
  riskState: "low",
  transportSummary: "Rail",
  hotelSummary: "Boutique",
  notes: [],
  savedItemIds: [],
  itinerary: [
    {
      id: "day-1",
      dayNumber: 1,
      date: "2026-06-21",
      title: "Arrival",
      destinationIds: ["dest-test"],
      riskNotes: [],
      activities: [
        {
          id: "act-1",
          title: "Tea walk",
          type: "experience",
          startsAt: "09:00",
          endsAt: "11:00",
          location: "Nuwara Eliya",
          cost: { amount: 20, currency: "USD" },
          riskLevel: "low",
          status: "planned",
        },
      ],
    },
  ],
  ...overrides,
});

test("discover tabs are URL-search parseable and invalid tabs fall back", () => {
  assert.equal(
    discoverSearchSchema.parse({ tab: "food", view: "calendar" }).tab,
    "food",
  );
  assert.equal(
    discoverSearchSchema.parse({ tab: "unknown" }).tab,
    "destinations",
  );
});

test("destination filtering combines query, province, category, budget, season and activity", () => {
  const results = filterDestinations(
    [
      destination({
        id: "dest-ella",
        name: "Ella Tea Trails",
        province: "Uva Province",
        category: "Hill Country",
      }),
      destination({
        id: "dest-galle",
        name: "Galle Fort",
        province: "Southern Province",
        category: "Heritage",
      }),
    ],
    {
      query: "tea",
      province: "Uva Province",
      category: "Hill Country",
      budget: "mid",
      season: "Jan-Apr",
      activity: "tea",
    },
  );

  assert.deepEqual(
    results.map((item) => item.id),
    ["dest-ella"],
  );
});

test("saved-item helpers persist save and unsave intent without duplicates", () => {
  const first = saveItemInList(
    [],
    { itemType: "destination", itemId: "dest-ella" },
    "demo-user",
    "2026-06-21T10:00:00.000Z",
  );
  const duplicate = saveItemInList(
    first.savedItems,
    { itemType: "destination", itemId: "dest-ella" },
    "demo-user",
    "2026-06-21T10:01:00.000Z",
  );
  const removed = unsaveItemFromList(
    duplicate.savedItems,
    { itemType: "destination", itemId: "dest-ella" },
    "demo-user",
  );

  assert.equal(first.changed, true);
  assert.equal(duplicate.changed, false);
  assert.equal(duplicate.savedItems.length, 1);
  assert.equal(removed.removed, true);
  assert.equal(removed.savedItems.length, 0);
});

test("trip status filtering returns only matching trip states", () => {
  const trips = [
    trip({ id: "current", status: "current" }),
    trip({ id: "draft", status: "draft" }),
  ];
  assert.deepEqual(
    filterTrips(trips, "draft").map((item) => item.id),
    ["draft"],
  );
  assert.equal(
    tripStatusSearchSchema.parse({ status: "previous" }).status,
    "previous",
  );
});

test("itinerary activity completion updates current trips and blocks previous trips", () => {
  const currentResult = setTripActivityStatusInList(
    [trip({})],
    "trip-current",
    "act-1",
    "completed",
    "demo-user",
  );
  const previousResult = setTripActivityStatusInList(
    [trip({ status: "previous" })],
    "trip-current",
    "act-1",
    "completed",
    "demo-user",
  );

  assert.equal(currentResult.changed, true);
  assert.equal(
    currentResult.trip?.itinerary[0]?.activities[0]?.status,
    "completed",
  );
  assert.equal(previousResult.changed, false);
});

test("server validation rejects untrusted mutation and planner input", () => {
  assert.throws(() =>
    savedItemInputSchema.parse({ itemType: "script", itemId: "dest-ella" }),
  );
  assert.throws(() =>
    plannerRequestSchema.parse({
      startingLocation: "Colombo",
      days: 3,
      budget: 500,
      currency: "USD",
      travellers: 1,
      interests: [],
      transport: "Rail",
      accommodationLevel: "Guesthouse",
      foodPreferences: [],
      mobilityRequirements: [],
      pace: "balanced",
      avoid: [],
    }),
  );
});
