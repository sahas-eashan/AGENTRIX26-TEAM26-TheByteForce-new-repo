import { createFileRoute } from "@tanstack/react-router";
import { useRouter } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  LifeBuoy,
  MapPin,
  Sparkles,
  X,
} from "lucide-react";
import { AppTopbar } from "@/components/app-topbar";
import { AlertCard } from "@/components/tourism/cards";
import { EmptyState } from "@/components/tourism/state";
import { StaticMap } from "@/components/tourism/static-map";
import { Button } from "@/components/ui/button";
import {
  applyProactiveReplanFn,
  getTripFn,
  listDestinationsFn,
  listAlertsFn,
  recordActivityFeedbackFn,
  requestProactiveReplanFn,
  setActivityStatusFn,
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

export const Route = createFileRoute("/_app/trips/$tripId/live")({
  loader: async ({ params }) => {
    const [trip, alerts, destinations] = await Promise.all([
      getTripFn({ data: { tripId: params.tripId } }),
      listAlertsFn({ data: {} }),
      listDestinationsFn({ data: {} }),
    ]);
    return { trip, alerts, destinations };
  },
  component: LiveTripMode,
});

function LiveTripMode() {
  const { trip, alerts, destinations } = Route.useLoaderData();
  const router = useRouter();
  const setActivityStatus = useServerFn(setActivityStatusFn);
  const requestReplan = useServerFn(requestProactiveReplanFn);
  const applyReplan = useServerFn(applyProactiveReplanFn);
  const recordFeedback = useServerFn(recordActivityFeedbackFn);
  const [monitoring, setMonitoring] = useState(false);
  const [checking, setChecking] = useState(false);
  const [feedbackFor, setFeedbackFor] = useState<string>();
  const [proposal, setProposal] = useState<{
    dayId: string;
    response: ProactiveReplanResponse;
  }>();
  if (!trip || trip.status === "previous") {
    return (
      <>
        <AppTopbar title="Live mode" />
        <div className="px-4 pb-8 lg:px-8">
          <EmptyState
            title="Live mode unavailable"
            detail="Live mode is only enabled for active, upcoming, or draft trips."
          />
        </div>
      </>
    );
  }
  const activeTrip = trip;
  const today = trip.itinerary[0];
  const nextActivity = today?.activities.find(
    (activity) => activity.status === "planned",
  );
  const routePoints = tripMapPoints(trip, destinations);
  const liveMapPoints = nextActivity
    ? [
        {
          id: nextActivity.id,
          label: nextActivity.location || nextActivity.title,
          detail: nextActivity.title,
        },
        ...routePoints,
      ]
    : routePoints;
  async function mark(status: "completed" | "skipped") {
    if (!nextActivity) return;
    await setActivityStatus({
      data: { tripId: activeTrip.id, activityId: nextActivity.id, status },
    });
    setFeedbackFor(nextActivity.id);
    await router.invalidate();
  }

  async function runMonitoringCheck() {
    if (!today) return;
    setChecking(true);
    try {
      const response = await requestReplan({
        data: {
          tripId: activeTrip.id,
          dayId: today.id,
          activityId: nextActivity?.id,
          trigger: "weather",
          reason:
            "Monitoring Agent periodic check: detect weather, risk, budget, and feasibility issues before the next planned activity.",
        },
      });
      setProposal({ dayId: today.id, response });
    } finally {
      setChecking(false);
    }
  }

  async function applyCurrentProposal() {
    if (!proposal) return;
    await applyReplan({
      data: {
        tripId: activeTrip.id,
        dayId: proposal.dayId,
        updateSummary: proposal.response.reason,
        day: proposal.response.updatedDay,
      },
    });
    setProposal(undefined);
    await router.invalidate();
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
    if (today && result.backend.shouldReplan) {
      setProposal({ dayId: today.id, response: result.backend });
    }
    setFeedbackFor(undefined);
    await router.invalidate();
  }

  useEffect(() => {
    if (!monitoring) return undefined;
    void runMonitoringCheck();
    const timer = window.setInterval(() => {
      void runMonitoringCheck();
    }, 120000);
    return () => window.clearInterval(timer);
  }, [monitoring]);

  return (
    <>
      <AppTopbar title="Live Trip Mode" />
      <div className="grid gap-6 px-4 pb-8 lg:grid-cols-[1fr_360px] lg:px-8">
        <section className="space-y-4">
          <div className="rounded-2xl border border-border bg-card p-5 shadow-card">
            <StaticMap
              title={`${trip.name} live map`}
              points={liveMapPoints}
              imageClassName="h-64"
              width={900}
              height={420}
              showList={false}
            />
            <p className="mt-4 text-sm text-muted-foreground">
              Current route location
            </p>
            <h1 className="mt-1 text-2xl font-bold">{trip.name}</h1>
            <div className="mt-4 grid gap-3 md:grid-cols-3">
              <Info
                icon={MapPin}
                label="Location"
                value={nextActivity?.location ?? "Awaiting next activity"}
              />
              <Info
                icon={AlertTriangle}
                label="Monitoring"
                value={monitoring ? "Periodic checks on" : "Manual checks only"}
              />
              <Info
                icon={Sparkles}
                label="Next action"
                value={nextActivity?.title ?? "No planned activity"}
              />
            </div>
          </div>
          <div className="rounded-xl border border-border bg-card p-5 shadow-card">
            <h2 className="font-bold">Today's timeline</h2>
            <div className="mt-4 space-y-3">
              {today?.activities.map((activity) => (
                <div key={activity.id} className="rounded-lg bg-muted p-3">
                  <p className="font-semibold">
                    {activity.startsAt}-{activity.endsAt} · {activity.title}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {activity.status}
                  </p>
                </div>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button disabled={!nextActivity} onClick={() => mark("completed")}>
              <Check /> Mark completed
            </Button>
            <Button
              disabled={!nextActivity}
              variant="outline"
              onClick={() => mark("skipped")}
            >
              <X /> Skip activity
            </Button>
            <Button
              variant="outline"
              disabled={checking || !today}
              onClick={runMonitoringCheck}
            >
              <Sparkles /> {checking ? "Checking..." : "Request replanning"}
            </Button>
            <Button
              variant={monitoring ? "secondary" : "outline"}
              disabled={!today}
              onClick={() => setMonitoring((current) => !current)}
            >
              {monitoring ? "Stop periodic checks" : "Start periodic checks"}
            </Button>
            <Button
              variant="destructive"
              onClick={() =>
                window.alert(
                  "Emergency support placeholder: call local emergency services, contact your hotel, and share your live location with your travel companion.",
                )
              }
            >
              <LifeBuoy /> Emergency/help
            </Button>
          </div>
          {feedbackFor ? (
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <h2 className="font-bold">Quick feedback</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                This helps the agents personalize future replans.
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {feedbackOptions.map((option) => (
                  <Button
                    key={option.starRating}
                    variant="outline"
                    onClick={() => sendFeedback(feedbackFor, option)}
                  >
                    {option.label}
                  </Button>
                ))}
              </div>
            </div>
          ) : null}
          {proposal ? (
            <div className="rounded-xl border border-primary/30 bg-primary-soft p-5 shadow-card">
              <h2 className="font-bold">{proposal.response.alertTitle}</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                {proposal.response.message}
              </p>
              <div className="mt-4 space-y-2">
                {proposal.response.alternatives.map((option, index) => (
                  <div
                    key={option.id}
                    className="rounded-lg bg-card p-3 text-sm"
                  >
                    <p className="font-semibold">
                      {index === proposal.response.recommendedOption
                        ? "Best option: "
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
              <div className="mt-4 flex flex-wrap gap-2">
                <Button onClick={applyCurrentProposal}>
                  <Check /> Apply replan
                </Button>
                <Button
                  variant="outline"
                  onClick={() => setProposal(undefined)}
                >
                  Ignore for now
                </Button>
              </div>
            </div>
          ) : null}
        </section>
        <aside className="space-y-4">
          {alerts.slice(0, 2).map((alert) => (
            <AlertCard key={alert.id} alert={alert} />
          ))}
        </aside>
      </div>
    </>
  );
}

function Info({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof MapPin;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-xl bg-muted p-3">
      <Icon className="h-4 w-4 text-primary" />
      <p className="mt-2 text-xs text-muted-foreground">{label}</p>
      <p className="text-sm font-semibold">{value}</p>
    </div>
  );
}
