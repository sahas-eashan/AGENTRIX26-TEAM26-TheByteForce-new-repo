import type { SavedItem, Trip } from "@/domain/tourism";

export function saveItemInList(
  savedItems: SavedItem[],
  input: Pick<SavedItem, "itemType" | "itemId">,
  userId: string,
  createdAt: string,
) {
  const exists = savedItems.find(
    (item) =>
      item.userId === userId &&
      item.itemType === input.itemType &&
      item.itemId === input.itemId,
  );
  if (exists) return { savedItems, item: exists, changed: false };

  const item: SavedItem = {
    id: `saved-${input.itemType}-${input.itemId}-${Date.parse(createdAt) || Date.now()}`,
    userId,
    itemType: input.itemType,
    itemId: input.itemId,
    createdAt,
  };

  return { savedItems: [item, ...savedItems], item, changed: true };
}

export function unsaveItemFromList(
  savedItems: SavedItem[],
  input: Pick<SavedItem, "itemType" | "itemId">,
  userId: string,
) {
  const next = savedItems.filter(
    (item) =>
      !(
        item.userId === userId &&
        item.itemType === input.itemType &&
        item.itemId === input.itemId
      ),
  );
  return { savedItems: next, removed: next.length !== savedItems.length };
}

export function setTripActivityStatusInList(
  trips: Trip[],
  tripId: string,
  activityId: string,
  status: "completed" | "skipped",
  userId: string,
) {
  let updatedTrip: Trip | undefined;
  let changed = false;
  const nextTrips = trips.map((trip) => {
    if (
      trip.userId !== userId ||
      trip.id !== tripId ||
      trip.status === "previous"
    )
      return trip;

    let tripChanged = false;
    const itinerary = trip.itinerary.map((day) => {
      const activities = day.activities.map((activity) => {
        if (activity.id !== activityId) return activity;
        tripChanged = true;
        return { ...activity, status };
      });
      return tripChanged ? { ...day, activities } : day;
    });

    if (!tripChanged) return trip;
    changed = true;
    updatedTrip = { ...trip, itinerary };
    return updatedTrip;
  });

  return { trips: nextTrips, trip: updatedTrip, changed };
}
