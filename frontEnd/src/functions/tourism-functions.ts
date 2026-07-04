import { createServerFn } from "@tanstack/react-start";
import type { SavedItem, Trip } from "@/domain/tourism";
import {
  checkTripRisk,
  generateTripPlan,
  requestProactiveReplan,
  sendPlannerChat,
  sendFeedbackLearning,
} from "@/services/ai-adapter";
import {
  activityMutationSchema,
  activityFeedbackSchema,
  applyReplanSchema,
  createReviewSchema,
  createTripSchema,
  destinationFiltersSchema,
  discoveryItemDetailsSchema,
  idSchema,
  listReviewsSchema,
  listTripsSchema,
  plannerChatRequestSchema,
  plannerRequestSchema,
  proactiveReplanInputSchema,
  riskCheckSchema,
  savedItemInputSchema,
  slugSchema,
  textFiltersSchema,
  tripIdSchema,
  updateItinerarySchema,
} from "@/functions/tourism-validation";

async function getTourismRepository() {
  return (await import("@/server/tourism-repository.server")).tourismRepository;
}

async function assertItemExists(input: Pick<SavedItem, "itemType" | "itemId">) {
  const tourismRepository = await getTourismRepository();
  const item = await tourismRepository.getDiscoveryItemDetails(
    input.itemType,
    input.itemId,
  );
  if (!item) throw new Error("Item does not exist");
}

export const getHomeData = createServerFn({ method: "GET" }).handler(
  async () => {
    const tourismRepository = await getTourismRepository();
    const [
      destinations,
      experiences,
      events,
      alerts,
      trips,
      savedItems,
      reviews,
    ] = await Promise.all([
      tourismRepository.listDestinations(),
      tourismRepository.listExperiences(),
      tourismRepository.listEvents(),
      tourismRepository.listAlerts(),
      tourismRepository.listTrips(),
      tourismRepository.getSavedItems(),
      tourismRepository.listReviews(),
    ]);
    return {
      destinations,
      experiences,
      events,
      alerts,
      trips,
      savedItems,
      reviews,
    };
  },
);

export const listDestinationsFn = createServerFn({ method: "GET" })
  .inputValidator(destinationFiltersSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.listDestinations(data ?? {});
  });

export const getDestinationBySlugFn = createServerFn({ method: "GET" })
  .inputValidator(slugSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.getDestinationBySlug(data.slug);
  });

export const listExperiencesFn = createServerFn({ method: "GET" })
  .inputValidator(textFiltersSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.listExperiences(data ?? {});
  });

export const getExperienceFn = createServerFn({ method: "GET" })
  .inputValidator(idSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.getExperience(data.id);
  });

export const listRestaurantsFn = createServerFn({ method: "GET" })
  .inputValidator(textFiltersSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.listRestaurants(data ?? {});
  });

export const listEventsFn = createServerFn({ method: "GET" })
  .inputValidator(textFiltersSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.listEvents(data ?? {});
  });

export const listHotelsFn = createServerFn({ method: "GET" })
  .inputValidator(textFiltersSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.listHotels(data ?? {});
  });

export const getHotelFn = createServerFn({ method: "GET" })
  .inputValidator(idSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.getHotel(data.id);
  });

export const listAlertsFn = createServerFn({ method: "GET" })
  .inputValidator(textFiltersSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.listAlerts(data ?? {});
  });

export const getSavedItemsFn = createServerFn({ method: "GET" }).handler(
  async () => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.getSavedItems();
  },
);

export const saveItemFn = createServerFn({ method: "POST" })
  .inputValidator(savedItemInputSchema)
  .handler(async ({ data }) => {
    await assertItemExists(data);
    const tourismRepository = await getTourismRepository();
    return tourismRepository.saveItem(data);
  });

export const unsaveItemFn = createServerFn({ method: "POST" })
  .inputValidator(savedItemInputSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.unsaveItem(data);
  });

export const addItemToTripFn = createServerFn({ method: "POST" })
  .inputValidator(savedItemInputSchema)
  .handler(async ({ data }) => {
    await assertItemExists(data);
    const tourismRepository = await getTourismRepository();
    return tourismRepository.addItemToTrip(data);
  });

export const getDiscoveryItemDetailsFn = createServerFn({ method: "GET" })
  .inputValidator(discoveryItemDetailsSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.getDiscoveryItemDetails(
      data.itemType,
      data.itemId,
    );
  });

export const listTripsFn = createServerFn({ method: "GET" })
  .inputValidator(listTripsSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.listTrips(data?.status);
  });

export const getTripFn = createServerFn({ method: "GET" })
  .inputValidator(tripIdSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.getTrip(data.tripId);
  });

export const createTripFn = createServerFn({ method: "POST" })
  .inputValidator(createTripSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.createTrip(data);
  });

export const updateItineraryFn = createServerFn({ method: "POST" })
  .inputValidator(updateItinerarySchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    const trip = await tourismRepository.updateItineraryOrder(
      data.tripId,
      data.dayId,
      data.activityIds,
    );
    if (!trip)
      throw new Error(
        "Trip, day or activities were invalid, or the trip is completed",
      );
    return trip;
  });

export const setActivityStatusFn = createServerFn({ method: "POST" })
  .inputValidator(activityMutationSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    const trip = await tourismRepository.setActivityStatus(
      data.tripId,
      data.activityId,
      data.status,
    );
    if (!trip)
      throw new Error("Activity update was invalid, or the trip is completed");
    return trip;
  });

export const requestProactiveReplanFn = createServerFn({ method: "POST" })
  .inputValidator(proactiveReplanInputSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    const trip = await tourismRepository.getTrip(data.tripId);
    if (!trip) throw new Error("Trip not found");
    const targetDay =
      (data.dayId
        ? trip.itinerary.find((day) => day.id === data.dayId)
        : undefined) ?? trip.itinerary.find((day) => day.activities.length);
    if (!targetDay) throw new Error("Trip has no itinerary day to replan");
    const targetActivity =
      (data.activityId
        ? targetDay.activities.find(
            (activity) => activity.id === data.activityId,
          )
        : undefined) ??
      targetDay.activities.find((activity) => activity.status === "planned") ??
      targetDay.activities[0];
    if (!targetActivity) throw new Error("Trip has no activity to replan");
    return requestProactiveReplan({
      ...agentTripPayload(trip, targetDay, targetActivity),
      trigger: data.trigger,
      reason:
        data.reason ??
        `Proactive monitoring check for ${targetActivity.title} in ${targetActivity.location || targetDay.title}.`,
    });
  });

export const applyProactiveReplanFn = createServerFn({ method: "POST" })
  .inputValidator(applyReplanSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    const trip = await tourismRepository.applyItineraryUpdate(
      data.tripId,
      data.dayId,
      {
        updateSummary: data.updateSummary,
        day: data.day,
      },
    );
    if (!trip) throw new Error("Trip or day was invalid, or trip is completed");
    return trip;
  });

export const recordActivityFeedbackFn = createServerFn({ method: "POST" })
  .inputValidator(activityFeedbackSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    const feedback = await tourismRepository.recordActivityFeedback(data);
    if (!feedback) throw new Error("Trip or activity was invalid");
    const trip = await tourismRepository.getTrip(data.tripId);
    const target = findTripActivity(trip, data.activityId);
    if (!trip || !target) throw new Error("Trip or activity was invalid");
    const backend = await sendFeedbackLearning({
      ...agentTripPayload(trip, target.day, target.activity),
      trigger: "feedback",
      reason: `User rated ${target.activity.title} ${data.starRating}/5 because ${data.reason}.`,
      feedback: {
        activityOrLocation: target.activity.title,
        rating: data.rating,
        starRating: data.starRating,
        reason: data.reason,
        sentiment: data.sentiment,
      },
      activityFeedback: [],
    });
    return { feedback, backend };
  });

export const listReviewsFn = createServerFn({ method: "GET" })
  .inputValidator(listReviewsSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.listReviews(data ?? {});
  });

export const createReviewFn = createServerFn({ method: "POST" })
  .inputValidator(createReviewSchema)
  .handler(async ({ data }) => {
    const tourismRepository = await getTourismRepository();
    return tourismRepository.createReview(data);
  });

export const generateTripPlanFn = createServerFn({ method: "POST" })
  .inputValidator(plannerRequestSchema)
  .handler(async ({ data }) => generateTripPlan(data));

export const plannerChatFn = createServerFn({ method: "POST" })
  .inputValidator(plannerChatRequestSchema)
  .handler(async ({ data }) => sendPlannerChat(data));

export const riskCheckFn = createServerFn({ method: "POST" })
  .inputValidator(riskCheckSchema)
  .handler(async ({ data }) => checkTripRisk(data));

function plannedRemainingCost(trip: Trip) {
  return trip.itinerary.reduce(
    (total, day) => total + (day.estimatedCost?.amount ?? 0),
    0,
  );
}

function findTripActivity(trip: Trip | undefined, activityId: string) {
  if (!trip) return undefined;
  for (const day of trip.itinerary) {
    const activity = day.activities.find((item) => item.id === activityId);
    if (activity) return { day, activity };
  }
  return undefined;
}

function agentTripPayload(
  trip: Trip,
  targetDay: Trip["itinerary"][number],
  targetActivity: Trip["itinerary"][number]["activities"][number],
) {
  return {
    tripId: trip.id,
    currentDay: targetDay.dayNumber,
    location: targetActivity.location || targetDay.title,
    activity: targetActivity.title,
    targetDate:
      targetDay.date && targetDay.date !== "Date not set"
        ? targetDay.date
        : undefined,
    completedActivities: trip.itinerary.flatMap((day) =>
      day.activities
        .filter((activity) => activity.status === "completed")
        .map((activity) => activity.title),
    ),
    upcomingActivities: targetDay.activities
      .filter((activity) => activity.status === "planned")
      .map((activity) => activity.title),
    remainingDays: Math.max(0, trip.itinerary.length - targetDay.dayNumber + 1),
    totalBudget: trip.budget.planned.amount,
    spentToDate: trip.budget.spent.amount,
    plannedRemainingCost: plannedRemainingCost(trip),
    currency: trip.budget.planned.currency,
    emergencyReserve: Math.round(trip.budget.planned.amount * 0.1 * 100) / 100,
  };
}
