export const DEMO_USER_ID = "demo-traveller-ruwan";

export type Money = {
  amount: number;
  currency: "USD" | "LKR" | "EUR" | "GBP" | "AUD";
};

export type GeoPoint = {
  lat: number;
  lng: number;
};

export type ExternalSource = {
  provider:
    | "geoapify"
    | "overpass"
    | "wikipedia"
    | "wikimedia"
    | "pexels"
    | "ticketmaster"
    | "predicthq"
    | "local"
    | "open-meteo";
  providerId: string;
  sourceUrl?: string;
};

export type TourismCategory =
  | "Heritage"
  | "Cultural"
  | "Wildlife"
  | "Beach"
  | "Hill Country"
  | "Nature"
  | "Adventure";

export type Destination = {
  id: string;
  slug: string;
  name: string;
  province: string;
  region: string;
  category: TourismCategory;
  activities: string[];
  budgetLevel?: "low" | "mid" | "high";
  season?: string[];
  bestTimeToVisit?: string;
  suggestedDuration?: string;
  openingHours?: string;
  entranceFee?: Money;
  rating?: number;
  image?: string;
  gallery: string[];
  summary?: string;
  description?: string;
  culturalGuidance: string[];
  riskInfo: string[];
  weather?: {
    condition: string;
    temperatureC?: number;
    rainChance?: number;
  };
  location: GeoPoint;
  nearbyDestinationIds: string[];
  nearbyRestaurantIds: string[];
  nearbyHotelIds: string[];
  source?: ExternalSource;
};

export type Experience = {
  id: string;
  title: string;
  destinationId: string;
  category:
    | "Culture"
    | "Wildlife"
    | "Food"
    | "Adventure"
    | "Wellness"
    | "Coast"
    | "Rail";
  duration?: string;
  difficulty?: "Easy" | "Moderate" | "Challenging";
  weatherDependency?: "Low" | "Medium" | "High";
  price?: Money;
  rating?: number;
  image?: string;
  description?: string;
  includes: string[];
  avoidWhen: string[];
  source?: ExternalSource;
};

export type Restaurant = {
  id: string;
  name: string;
  destinationId?: string;
  location: string;
  cuisine: string[];
  dietary: string[];
  priceRange?: "$" | "$$" | "$$$";
  isOpenNow?: boolean;
  openingHours?: string;
  rating?: number;
  image?: string;
  summary?: string;
  source?: ExternalSource;
};

export type Event = {
  id: string;
  title: string;
  location: string;
  destinationId?: string;
  category: "Festival" | "Culture" | "Food" | "Sport" | "Nature";
  startsAt?: string;
  endsAt?: string;
  crowdLevel?: "Low" | "Medium" | "High";
  travelImpact?: "Low" | "Medium" | "High";
  image?: string;
  summary?: string;
  source?: ExternalSource;
};

export type Hotel = {
  id: string;
  name: string;
  destinationId?: string;
  location: string;
  level?: "Guesthouse" | "Boutique" | "Resort" | "Eco lodge" | "City hotel";
  facilities: string[];
  pricePerNight?: Money;
  rating?: number;
  image?: string;
  summary?: string;
  source?: ExternalSource;
};

export type ItineraryActivity = {
  id: string;
  title: string;
  type:
    | "destination"
    | "experience"
    | "restaurant"
    | "hotel"
    | "transport"
    | "free-time";
  refId?: string;
  startsAt: string;
  endsAt: string;
  location: string;
  cost: Money;
  transport?: string;
  notes?: string;
  riskLevel: "low" | "medium" | "high";
  status: "planned" | "completed" | "skipped";
};

export type ItineraryDay = {
  id: string;
  dayNumber: number;
  date: string;
  title: string;
  destinationIds: string[];
  activities: ItineraryActivity[];
  riskNotes: string[];
  estimatedCost?: Money;
  hotelArea?: string;
  mealSuggestions?: string[];
};

export type ActivityFeedback = {
  id: string;
  tripId: string;
  activityId: string;
  activityTitle: string;
  rating: string;
  starRating: 1 | 2 | 3 | 4 | 5;
  reason: string;
  sentiment: "positive" | "neutral" | "negative";
  createdAt: string;
};

export type Trip = {
  id: string;
  userId: string;
  name: string;
  status: "current" | "upcoming" | "previous" | "draft";
  startsAt?: string;
  endsAt?: string;
  travellerCount: number;
  destinationIds: string[];
  budget: {
    planned: Money;
    spent: Money;
  };
  riskState: "low" | "watch" | "high";
  transportSummary: string;
  hotelSummary: string;
  notes: string[];
  itinerary: ItineraryDay[];
  savedItemIds: string[];
};

export type SavedItem = {
  id: string;
  userId: string;
  itemType: "destination" | "restaurant" | "event" | "experience" | "hotel";
  itemId: string;
  createdAt: string;
};

export type Review = {
  id: string;
  userId: string;
  authorName: string;
  targetType: "destination" | "restaurant" | "event" | "experience" | "hotel";
  targetId: string;
  rating: number;
  title: string;
  body: string;
  photos: string[];
  createdAt: string;
  helpfulCount: number;
  reported: boolean;
};

export type TravelAlert = {
  id: string;
  severity: "info" | "watch" | "warning" | "critical";
  category: "weather" | "transport" | "attraction" | "safety";
  location: string;
  sourceName: string;
  lastUpdated: string;
  affectedTripId?: string;
  affectedActivityId?: string;
  title: string;
  detail: string;
  recommendedAction: string;
  status: "continue" | "modify" | "replace";
  isMock: true;
};

export type UserProfile = {
  id: string;
  name: string;
  homeCountry: string;
  preferredCurrency: Money["currency"];
  dietaryPreferences: string[];
  mobilityRequirements: string[];
};

export type PlannerRequest = {
  startingLocation: string;
  startDate: string;
  endDate?: string;
  days: number;
  budget: number;
  currency: Money["currency"];
  travellers: number;
  interests: string[];
  transport: string;
  accommodationLevel: string;
  foodPreferences: string[];
  mobilityRequirements: string[];
  pace: "relaxed" | "balanced" | "packed";
  avoid: string[];
};

export type PlannerResponse = {
  id: string;
  mode: "backend";
  summary: string;
  estimatedCost: Money;
  days: {
    dayNumber: number;
    title: string;
    destinations: string[];
    activities: string[];
    transport: string[];
    hotelArea?: string;
    mealSuggestions: string[];
    estimatedCost: Money;
    riskNotes: string[];
    timeFeasible: boolean;
  }[];
  riskNotes: string[];
  budgetStatus: "within_budget" | "tight" | "over_budget";
  requiresConfirmation: boolean;
  workflowEvents: {
    id: string;
    fromAgent: string;
    toAgent: string;
    label: string;
    status: "completed";
  }[];
  sourceRequest: Money;
};

/**
 * One visible AI Planner chat bubble.
 *
 * The frontend only stores user/assistant display text here; the backend is
 * still responsible for routing, validation, and plan generation.
 */
export type PlannerChatMessage = {
  role: "user" | "assistant";
  message: string;
};

/**
 * Planner chat request sent to the Python AI backend.
 *
 * `currentForm` lets chat reuse existing guided-form preferences without
 * replacing strict validation of the user's natural-language request.
 */
export type PlannerChatRequest = {
  message: string;
  history: PlannerChatMessage[];
  currentForm?: PlannerRequest;
};

/**
 * Planner chat response from the backend.
 *
 * `conversation` means the agent is asking/answering before a full workflow
 * runs. `workflow` includes a normal validated PlannerResponse preview.
 */
export type PlannerChatResponse = {
  mode: "backend";
  kind: "conversation" | "workflow";
  message: string;
  questions: string[];
  request?: PlannerRequest;
  plan?: PlannerResponse;
};

export type RiskCheckRequest = {
  destinationIds: string[];
  dateRange?: {
    startDate: string;
    endDate: string;
  };
  activityIds?: string[];
};

export type RiskCheckResponse = {
  mode: "backend" | "mock";
  level: "low" | "watch" | "high";
  notes: string[];
  recommendedActions: string[];
};

export type ProactiveReplanRequest = {
  tripId: string;
  currentDay: number;
  location: string;
  activity: string;
  targetDate?: string;
  completedActivities: string[];
  upcomingActivities: string[];
  remainingDays: number;
  trigger: "weather" | "manual" | "feedback" | "budget" | "transport";
  reason: string;
  feedback?: {
    activityOrLocation: string;
    rating: string;
    starRating: 1 | 2 | 3 | 4 | 5;
    reason: string;
    sentiment: "positive" | "neutral" | "negative";
  };
  activityFeedback?: {
    activityOrLocation: string;
    rating: string;
    starRating: 1 | 2 | 3 | 4 | 5;
    reason: string;
    sentiment: "positive" | "neutral" | "negative";
  }[];
  totalBudget: number;
  spentToDate: number;
  plannedRemainingCost: number;
  currency: Money["currency"];
  emergencyReserve: number;
};

export type ProactiveReplanResponse = {
  mode: "backend";
  alertTitle: string;
  message: string;
  reason: string;
  shouldReplan: boolean;
  recommendedOption: number;
  alternatives: {
    id: string;
    description: string;
    costDifference: Money;
    budgetStatus: "within_budget" | "tight" | "over_budget";
  }[];
  budgetStatus: "within_budget" | "tight" | "over_budget";
  feedbackQuestions?: string[];
  updatedDay: {
    dayNumber: number;
    title: string;
    activities: string[];
    transport: string[];
    hotelArea?: string;
    mealSuggestions: string[];
    estimatedCost: Money;
    riskNotes: string[];
  };
  workflowEvents: PlannerResponse["workflowEvents"];
};
