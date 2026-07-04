import { z } from "zod";

export const itemTypeSchema = z.enum([
  "destination",
  "restaurant",
  "event",
  "experience",
  "hotel",
]);
export const tripStatusSchema = z.enum([
  "current",
  "upcoming",
  "previous",
  "draft",
]);
export const activityStatusSchema = z.enum(["completed", "skipped"]);

export const savedItemInputSchema = z.object({
  itemType: itemTypeSchema,
  itemId: z.string().min(3).max(80),
});

export const discoveryItemDetailsSchema = savedItemInputSchema;

export const destinationFiltersSchema = z
  .object({
    query: z.string().max(80).optional(),
    province: z.string().max(80).optional(),
    category: z.string().max(40).optional(),
    budget: z.string().max(20).optional(),
    season: z.string().max(30).optional(),
    activity: z.string().max(40).optional(),
  })
  .optional();

export const textFiltersSchema = z
  .object({
    query: z.string().max(80).optional(),
    category: z.string().max(40).optional(),
    difficulty: z.string().max(40).optional(),
    weatherDependency: z.string().max(40).optional(),
    cuisine: z.string().max(40).optional(),
    dietary: z.string().max(40).optional(),
    priceRange: z.string().max(8).optional(),
    openNow: z.boolean().optional(),
    minRating: z.number().min(0).max(5).optional(),
    location: z.string().max(80).optional(),
    from: z.string().max(20).optional(),
    view: z.enum(["list", "calendar"]).optional(),
    destinationId: z.string().max(80).optional(),
    level: z.string().max(40).optional(),
    facility: z.string().max(80).optional(),
    maxPrice: z.number().min(1).max(5000).optional(),
    severity: z.string().max(30).optional(),
  })
  .optional();

export const slugSchema = z.object({
  slug: z
    .string()
    .min(2)
    .max(120)
    .regex(/^[a-z0-9-]+$/),
});

export const idSchema = z.object({
  id: z.string().min(3).max(120),
});

export const tripIdSchema = z.object({
  tripId: z.string().min(3).max(120),
});

export const listTripsSchema = z
  .object({
    status: tripStatusSchema.optional(),
  })
  .optional();

export const createTripSchema = z.object({
  name: z.string().min(3).max(120),
  startsAt: z.string().max(20).optional(),
  endsAt: z.string().max(20).optional(),
  travellerCount: z.number().int().min(1).max(20),
  destinationIds: z.array(z.string().min(3).max(120)).max(12),
  plannedBudget: z.number().min(0).max(10000000),
  currency: z.enum(["USD", "LKR", "EUR", "GBP", "AUD"]),
  itinerary: z
    .array(
      z.object({
        dayNumber: z.number().int().min(1).max(30),
        title: z.string().min(2).max(120),
        date: z.string().max(20).optional(),
        destinations: z.array(z.string().min(2).max(120)).min(1).max(8),
        activities: z.array(z.string().min(2).max(200)).min(1).max(20),
        transport: z.array(z.string().min(1).max(160)).max(12),
        hotelArea: z.string().max(200).optional(),
        mealSuggestions: z.array(z.string().min(1).max(160)).max(12),
        estimatedCost: z.object({
          amount: z.number().min(0).max(10000000),
          currency: z.enum(["USD", "LKR", "EUR", "GBP", "AUD"]),
        }),
        riskNotes: z.array(z.string().min(1).max(500)).max(20),
      }),
    )
    .min(1)
    .max(30),
});

export const updateItinerarySchema = z.object({
  tripId: z.string().min(3).max(120),
  dayId: z.string().min(3).max(120),
  activityIds: z.array(z.string().min(3).max(120)).min(1).max(24),
});

export const activityMutationSchema = z.object({
  tripId: z.string().min(3).max(120),
  activityId: z.string().min(3).max(120),
  status: activityStatusSchema,
});

export const createReviewSchema = z.object({
  targetType: itemTypeSchema,
  targetId: z.string().min(3).max(120),
  rating: z.number().int().min(1).max(5),
  title: z.string().min(3).max(100),
  body: z.string().min(10).max(1000),
});

export const listReviewsSchema = z
  .object({
    targetType: itemTypeSchema.optional(),
    targetId: z.string().min(3).max(120).optional(),
  })
  .optional();

export const plannerRequestSchema = z.object({
  startingLocation: z.string().min(2).max(120),
  startDate: z.string().min(10).max(20),
  endDate: z.string().max(20).optional(),
  days: z.number().int().min(1).max(30),
  budget: z.number().min(0).max(10000000),
  currency: z.enum(["USD", "LKR", "EUR", "GBP", "AUD"]),
  travellers: z.number().int().min(1).max(20),
  interests: z.array(z.string().min(2).max(40)).min(1).max(12),
  transport: z.string().min(2).max(80),
  accommodationLevel: z.string().min(2).max(80),
  foodPreferences: z.array(z.string().min(2).max(60)).max(12),
  mobilityRequirements: z.array(z.string().min(2).max(80)).max(12),
  pace: z.enum(["relaxed", "balanced", "packed"]),
  avoid: z.array(z.string().min(2).max(80)).max(12),
});

export const plannerChatRequestSchema = z.object({
  // Chat accepts free text, but still limits memory and payload size before it
  // crosses the server boundary.
  message: z.string().min(1).max(4000),
  history: z
    .array(
      z.object({
        role: z.enum(["user", "assistant"]),
        message: z.string().min(1).max(4000),
      }),
    )
    .max(20)
    .default([]),
  currentForm: plannerRequestSchema.optional(),
});

export const riskCheckSchema = z.object({
  destinationIds: z.array(z.string().min(3).max(120)).min(1).max(12),
  dateRange: z
    .object({
      startDate: z.string().max(20),
      endDate: z.string().max(20),
    })
    .optional(),
  activityIds: z.array(z.string().min(3).max(120)).max(24).optional(),
});

export const proactiveReplanInputSchema = z.object({
  tripId: z.string().min(3).max(120),
  dayId: z.string().min(3).max(120).optional(),
  activityId: z.string().min(3).max(120).optional(),
  trigger: z
    .enum(["weather", "manual", "feedback", "budget", "transport"])
    .default("weather"),
  reason: z.string().min(3).max(500).optional(),
});

export const applyReplanSchema = z.object({
  tripId: z.string().min(3).max(120),
  dayId: z.string().min(3).max(120),
  updateSummary: z.string().min(3).max(500),
  day: z.object({
    title: z.string().min(2).max(120),
    activities: z.array(z.string().min(2).max(200)).min(1).max(20),
    transport: z.array(z.string().min(1).max(160)).max(12),
    hotelArea: z.string().max(200).optional(),
    mealSuggestions: z.array(z.string().min(1).max(160)).max(12),
    estimatedCost: z.object({
      amount: z.number().min(0).max(10000000),
      currency: z.enum(["USD", "LKR", "EUR", "GBP", "AUD"]),
    }),
    riskNotes: z.array(z.string().min(1).max(500)).max(20),
  }),
});

export const activityFeedbackSchema = z.object({
  tripId: z.string().min(3).max(120),
  activityId: z.string().min(3).max(120),
  rating: z.string().min(1).max(40),
  starRating: z.union([
    z.literal(1),
    z.literal(2),
    z.literal(3),
    z.literal(4),
    z.literal(5),
  ]),
  reason: z.string().min(1).max(500),
  sentiment: z.enum(["positive", "neutral", "negative"]),
});
