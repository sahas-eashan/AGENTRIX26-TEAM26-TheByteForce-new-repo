import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { useRouter } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { ArrowDown, ArrowUp, Check, FileDown, Sparkles, X } from "lucide-react";
import { AppTopbar } from "@/components/app-topbar";
import { EmptyState } from "@/components/tourism/state";
import { StaticMap } from "@/components/tourism/static-map";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  getTripFn,
  applyProactiveReplanFn,
  listDestinationsFn,
  recordActivityFeedbackFn,
  requestProactiveReplanFn,
  setActivityStatusFn,
  updateItineraryFn,
} from "@/functions/tourism-functions";
import type { ProactiveReplanResponse } from "@/domain/tourism";
import { tripMapPoints } from "@/lib/map-points";

type FeedbackOption = {
  label: string;
  rating: string;
  starRating: 1 | 2 | 3 | 4 | 5;
  reason: string;
  sentiment: "positive" | "neutral" | "negative";
};

const feedbackOptions: FeedbackOption[] = [
  {
    label: "5 - loved it",
    rating: "5",
    starRating: 5,
    reason: "loved the activity",
    sentiment: "positive",
  },
  {
    label: "4 - good",
    rating: "4",
    starRating: 4,
    reason: "enjoyed the activity",
    sentiment: "positive",
  },
  {
    label: "3 - okay",
    rating: "3",
    starRating: 3,
    reason: "felt neutral about the activity",
    sentiment: "neutral",
  },
  {
    label: "2 - not great",
    rating: "2",
    starRating: 2,
    reason: "did not enjoy the activity much",
    sentiment: "negative",
  },
  {
    label: "1 - bad",
    rating: "1",
    starRating: 1,
    reason: "had a bad experience",
    sentiment: "negative",
  },
];

export const Route = createFileRoute("/_app/trips/$tripId")({
  loader: async ({ params }) => {
    const [trip, destinations] = await Promise.all([
      getTripFn({ data: { tripId: params.tripId } }),
      listDestinationsFn({ data: {} }),
    ]);
    return { trip, destinations };
  },
  head: () => ({ meta: [{ title: "Trip Workspace — Serendib" }] }),
  component: TripWorkspace,
});

function TripWorkspace() {
  const { trip, destinations } = Route.useLoaderData();
  const router = useRouter();
  const setActivityStatus = useServerFn(setActivityStatusFn);
  const updateItinerary = useServerFn(updateItineraryFn);
  const requestReplan = useServerFn(requestProactiveReplanFn);
  const applyReplan = useServerFn(applyProactiveReplanFn);
  const recordFeedback = useServerFn(recordActivityFeedbackFn);
  const [pending, setPending] = useState<string>();
  const [feedbackFor, setFeedbackFor] = useState<string>();
  const [replan, setReplan] = useState<{
    dayId: string;
    response: ProactiveReplanResponse;
  }>();
  const [replanningDay, setReplanningDay] = useState<string>();

  if (!trip) {
    return (
      <>
        <AppTopbar title="Trip" />
        <div className="px-4 pb-8 lg:px-8">
          <EmptyState
            title="Trip not found"
            detail="This trip is not in local persistence."
          />
        </div>
      </>
    );
  }

  const activeTrip = trip;
  const isCompleted = trip.status === "previous";

  async function mark(activityId: string, status: "completed" | "skipped") {
    setPending(activityId);
    try {
      await setActivityStatus({
        data: { tripId: activeTrip.id, activityId, status },
      });
      setFeedbackFor(activityId);
      await router.invalidate();
    } finally {
      setPending(undefined);
    }
  }

  async function sendFeedback(activityId: string, option: FeedbackOption) {
    const result = await recordFeedback({
      data: {
        tripId: activeTrip.id,
        activityId,
        rating: option.rating,
        starRating: option.starRating,
        reason: option.reason,
        sentiment: option.sentiment,
      },
    });
    const day = activeTrip.itinerary.find((item) =>
      item.activities.some((activity) => activity.id === activityId),
    );
    if (day && result.backend.shouldReplan) {
      setReplan({ dayId: day.id, response: result.backend });
    }
    setFeedbackFor(undefined);
    await router.invalidate();
  }

  async function replanDay(dayId: string, activityId?: string) {
    setReplanningDay(dayId);
    try {
      const response = await requestReplan({
        data: {
          tripId: activeTrip.id,
          dayId,
          activityId,
          trigger: "weather",
          reason:
            "Proactive monitoring check: verify whether weather or risk affects this planned day and propose safer alternatives.",
        },
      });
      setReplan({ dayId, response });
    } finally {
      setReplanningDay(undefined);
    }
  }

  async function applyCurrentReplan() {
    if (!replan) return;
    await applyReplan({
      data: {
        tripId: activeTrip.id,
        dayId: replan.dayId,
        updateSummary: replan.response.reason,
        day: replan.response.updatedDay,
      },
    });
    setReplan(undefined);
    await router.invalidate();
  }

  async function move(dayId: string, activityId: string, direction: -1 | 1) {
    const day = activeTrip.itinerary.find((item) => item.id === dayId);
    if (!day) return;
    const index = day.activities.findIndex(
      (activity) => activity.id === activityId,
    );
    const next = index + direction;
    if (next < 0 || next >= day.activities.length) return;
    const ids = day.activities.map((activity) => activity.id);
    [ids[index], ids[next]] = [ids[next], ids[index]];
    await updateItinerary({
      data: { tripId: activeTrip.id, dayId, activityIds: ids },
    });
    await router.invalidate();
  }

  return (
    <>
      <AppTopbar title={trip.name} />
      <div className="px-4 pb-8 lg:px-8">
        <div className="mb-5 rounded-2xl border border-border bg-card p-5 shadow-card">
          <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
            <div>
              <Badge>{trip.status}</Badge>
              <h1 className="mt-2 text-2xl font-bold">{trip.name}</h1>
              <p className="mt-1 text-sm text-muted-foreground">
                {trip.startsAt ?? "Dates not set"}{" "}
                {trip.endsAt ? `to ${trip.endsAt}` : ""} · {trip.travellerCount}{" "}
                travellers
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {trip.status !== "previous" ? (
                <Button asChild>
                  <Link to="/trips/$tripId/live" params={{ tripId: trip.id }}>
                    Live mode
                  </Link>
                </Button>
              ) : null}
              <Button variant="outline" onClick={() => window.print()}>
                <FileDown /> Export / print
              </Button>
            </div>
          </div>
        </div>

        <Tabs defaultValue="overview">
          <TabsList className="mb-4 flex h-auto flex-wrap justify-start">
            {["overview", "itinerary", "map", "budget", "saved"].map((tab) => (
              <TabsTrigger key={tab} value={tab} className="capitalize">
                {tab === "saved" ? "Saved items" : tab}
              </TabsTrigger>
            ))}
          </TabsList>
          <TabsContent value="overview">
            <div className="grid gap-4 md:grid-cols-2">
              <Info title="Transport" body={trip.transportSummary} />
              <Info title="Hotels" body={trip.hotelSummary} />
              <Info title="Risk state" body={trip.riskState} />
              <Info title="Notes" body={trip.notes.join(" ")} />
            </div>
          </TabsContent>
          <TabsContent value="itinerary">
            <div className="space-y-4">
              {trip.itinerary.length ? (
                trip.itinerary.map((day) => (
                  <section
                    key={day.id}
                    className="rounded-xl border border-border bg-card p-5 shadow-card"
                  >
                    <h2 className="font-bold">
                      Day {day.dayNumber}: {day.title}
                    </h2>
                    <p className="text-sm text-muted-foreground">{day.date}</p>
                    <div className="mt-2 flex flex-wrap gap-2 text-sm text-muted-foreground">
                      {day.estimatedCost ? (
                        <Badge variant="secondary">
                          Day estimate: {day.estimatedCost.currency}{" "}
                          {day.estimatedCost.amount}
                        </Badge>
                      ) : null}
                      {day.hotelArea ? (
                        <Badge variant="outline">Stay: {day.hotelArea}</Badge>
                      ) : null}
                    </div>
                    {day.mealSuggestions?.length ? (
                      <p className="mt-2 text-sm text-muted-foreground">
                        Meals: {day.mealSuggestions.join(", ")}
                      </p>
                    ) : null}
                    <div className="mt-4 space-y-3">
                      {day.activities.map((activity) => (
                        <div
                          key={activity.id}
                          className="rounded-lg border border-border p-3"
                        >
                          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                            <div>
                              <p className="font-semibold">
                                {activity.startsAt}-{activity.endsAt} ·{" "}
                                {activity.title}
                              </p>
                              <p className="text-sm text-muted-foreground">
                                {activity.location} ·{" "}
                                {activity.cost.amount > 0
                                  ? `${activity.cost.currency} ${activity.cost.amount}`
                                  : "Included in day estimate"}
                                {activity.transport
                                  ? ` · ${activity.transport}`
                                  : ""}
                              </p>
                              <Badge
                                className="mt-2"
                                variant={
                                  activity.riskLevel === "high"
                                    ? "destructive"
                                    : "secondary"
                                }
                              >
                                {activity.riskLevel} risk
                              </Badge>
                              <Badge className="ml-2 mt-2" variant="outline">
                                {activity.status}
                              </Badge>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              <Button
                                size="icon"
                                variant="outline"
                                disabled={isCompleted}
                                onClick={() => move(day.id, activity.id, -1)}
                                aria-label="Move activity up"
                              >
                                <ArrowUp />
                              </Button>
                              <Button
                                size="icon"
                                variant="outline"
                                disabled={isCompleted}
                                onClick={() => move(day.id, activity.id, 1)}
                                aria-label="Move activity down"
                              >
                                <ArrowDown />
                              </Button>
                              <Button
                                size="sm"
                                disabled={
                                  isCompleted || pending === activity.id
                                }
                                onClick={() => mark(activity.id, "completed")}
                              >
                                <Check /> Complete
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={
                                  isCompleted || pending === activity.id
                                }
                                onClick={() => mark(activity.id, "skipped")}
                              >
                                <X /> Skip
                              </Button>
                            </div>
                          </div>
                          {feedbackFor === activity.id ? (
                            <div className="mt-3 rounded-lg bg-primary-soft p-3">
                              <p className="text-sm font-semibold">
                                How was this activity?
                              </p>
                              <div className="mt-2 flex flex-wrap gap-2">
                                {feedbackOptions.map((option) => (
                                  <Button
                                    key={option.starRating}
                                    type="button"
                                    variant="outline"
                                    onClick={() =>
                                      sendFeedback(activity.id, option)
                                    }
                                  >
                                    {option.label}
                                  </Button>
                                ))}
                              </div>
                            </div>
                          ) : null}
                        </div>
                      ))}
                    </div>
                    <Button
                      className="mt-4"
                      variant="outline"
                      disabled={isCompleted}
                      onClick={() => replanDay(day.id)}
                    >
                      <Sparkles />{" "}
                      {replanningDay === day.id
                        ? "Replanning..."
                        : "Replan day"}
                    </Button>
                    {replan?.dayId === day.id ? (
                      <div className="mt-4 rounded-xl border border-primary/30 bg-primary-soft p-4">
                        <h3 className="font-bold">
                          {replan.response.alertTitle}
                        </h3>
                        <p className="mt-1 text-sm text-muted-foreground">
                          {replan.response.message}
                        </p>
                        <div className="mt-3 space-y-2">
                          {replan.response.alternatives.map((option, index) => (
                            <div
                              key={option.id}
                              className="rounded-lg bg-card p-3 text-sm"
                            >
                              <p className="font-semibold">
                                {index === replan.response.recommendedOption
                                  ? "Recommended: "
                                  : ""}
                                {option.description}
                              </p>
                              <p className="text-muted-foreground">
                                Cost change: {option.costDifference.currency}{" "}
                                {option.costDifference.amount} · Budget:{" "}
                                {option.budgetStatus.replaceAll("_", " ")}
                              </p>
                            </div>
                          ))}
                        </div>
                        <div className="mt-3 flex flex-wrap gap-2">
                          <Button onClick={applyCurrentReplan}>
                            <Check /> Apply proposed update
                          </Button>
                          <Button
                            variant="outline"
                            onClick={() => setReplan(undefined)}
                          >
                            Keep current day
                          </Button>
                        </div>
                      </div>
                    ) : null}
                  </section>
                ))
              ) : (
                <EmptyState
                  title="No itinerary days yet"
                  detail="Use the planner to generate a day-by-day itinerary."
                />
              )}
            </div>
          </TabsContent>
          <TabsContent value="map">
            <StaticMap
              title={`${trip.name} route preview`}
              points={tripMapPoints(trip, destinations)}
              imageClassName="min-h-[480px]"
              width={1000}
              height={620}
            />
          </TabsContent>
          <TabsContent value="budget">
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <p className="text-sm text-muted-foreground">Spent vs planned</p>
              <p className="mt-2 text-3xl font-bold">
                ${trip.budget.spent.amount} / ${trip.budget.planned.amount}
              </p>
            </div>
          </TabsContent>
          <TabsContent value="saved">
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              {trip.savedItemIds.length
                ? trip.savedItemIds.join(", ")
                : "No saved items attached."}
            </div>
          </TabsContent>
        </Tabs>
      </div>
    </>
  );
}

function Info({ title, body }: { title: string; body: string }) {
  return (
    <div className="rounded-xl border border-border bg-card p-5 shadow-card">
      <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
        {title}
      </p>
      <p className="mt-2 text-sm font-semibold">{body}</p>
    </div>
  );
}
