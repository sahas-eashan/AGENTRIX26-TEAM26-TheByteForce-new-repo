import { createFileRoute, Link, useRouter } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { useState, type FormEvent, type ReactNode } from "react";
import {
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  DollarSign,
  Loader2,
  MessageCircle,
  Save,
  Send,
  ShieldAlert,
  Sparkles,
  Users,
} from "lucide-react";
import { AppTopbar } from "@/components/app-topbar";
import { StaticMap } from "@/components/tourism/static-map";
import { EmptyState, ErrorState } from "@/components/tourism/state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type {
  PlannerChatMessage,
  PlannerRequest,
  PlannerResponse,
} from "@/domain/tourism";
import {
  createTripFn,
  generateTripPlanFn,
  plannerChatFn,
} from "@/functions/tourism-functions";

export const Route = createFileRoute("/_app/planner")({
  head: () => ({
    meta: [
      { title: "AI Trip Planner — Serendib" },
      {
        name: "description",
        content:
          "Generate Sri Lanka itinerary previews through a backend-ready AI planner adapter.",
      },
    ],
  }),
  component: Planner,
});

const interestOptions = [
  "Culture",
  "Wildlife",
  "Beaches",
  "Hill country",
  "Food",
  "Rail",
  "Surf",
  "Wellness",
];
const foodOptions = [
  "Seafood",
  "Vegetarian",
  "Vegan",
  "Halal options",
  "Mild spice",
  "Street food",
];
const avoidOptions = [
  "Long hikes",
  "Very early starts",
  "Crowds",
  "Long drives",
  "Boat trips",
  "High-altitude roads",
];

const initialForm: PlannerRequest = {
  startingLocation: "Colombo / Bandaranaike International Airport",
  startDate: "2026-07-15",
  endDate: "2026-07-22",
  days: 7,
  budget: 1800,
  currency: "USD",
  travellers: 2,
  interests: ["Culture", "Hill country", "Food"],
  transport: "Private car with scenic rail segments",
  accommodationLevel: "Boutique mid-range",
  foodPreferences: ["Seafood", "Vegetarian"],
  mobilityRequirements: [],
  pace: "balanced",
  avoid: ["Long drives"],
};

/**
 * Main AI Planner screen.
 *
 * The guided form and chat mode intentionally share the same `form` and `plan`
 * state. Chat-generated plans therefore land in the exact same preview/save
 * flow as form-generated plans instead of becoming a separate, weaker path.
 */
function Planner() {
  const [mode, setMode] = useState<"form" | "chat">("form");
  const [step, setStep] = useState(0);
  const [form, setForm] = useState<PlannerRequest>(initialForm);
  const [plan, setPlan] = useState<PlannerResponse>();
  const [error, setError] = useState<string>();
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(false);
  const [chatInput, setChatInput] = useState("");
  const [chatMessages, setChatMessages] = useState<PlannerChatMessage[]>([
    {
      role: "assistant",
      message:
        "Tell me your Sri Lanka trip idea naturally. Include days, starting point, budget, and interests when you can.",
    },
  ]);
  const generatePlan = useServerFn(generateTripPlanFn);
  const plannerChat = useServerFn(plannerChatFn);
  const createTrip = useServerFn(createTripFn);
  const router = useRouter();

  function patch(next: Partial<PlannerRequest>) {
    setForm((current) => ({ ...current, ...next }));
  }

  function toggleList(
    key: "interests" | "foodPreferences" | "avoid" | "mobilityRequirements",
    value: string,
  ) {
    setForm((current) => {
      const list = current[key];
      return {
        ...current,
        [key]: list.includes(value)
          ? list.filter((item) => item !== value)
          : [...list, value],
      };
    });
  }

  async function submit() {
    setLoading(true);
    setError(undefined);
    try {
      const response = await generatePlan({ data: form });
      setPlan(response);
      setStep(3);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not generate itinerary",
      );
    } finally {
      setLoading(false);
    }
  }

  /**
   * Send one natural-language planner turn to the Python backend.
   *
   * The frontend only manages optimistic chat display state here. It does not
   * parse travel facts, fill missing critical fields, or create fallback plans;
   * those decisions remain inside the CrewAI/backend planning boundary.
   */
  async function submitChat(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = chatInput.trim();
    if (!message || loading) return;
    const nextMessages: PlannerChatMessage[] = [
      ...chatMessages,
      { role: "user", message },
    ];
    setChatInput("");
    setChatMessages(nextMessages);
    setLoading(true);
    setError(undefined);
    try {
      const response = await plannerChat({
        data: {
          message,
          // Pass prior messages as memory, but not the just-appended optimistic
          // user message because the backend receives it separately as `message`.
          history: chatMessages,
          currentForm: form,
        },
      });
      setChatMessages((current) => [
        ...current,
        {
          role: "assistant",
          message: response.message,
        },
      ]);
      // A workflow response contains normalized form data plus a normal planner
      // preview, so users can switch back to Guided form and inspect/edit it.
      if (response.request) setForm(response.request);
      if (response.plan) {
        setPlan(response.plan);
        setStep(3);
      }
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Planner chat could not respond";
      setError(message);
      setChatMessages((current) => [
        ...current,
        {
          role: "assistant",
          message,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  async function saveAsTrip() {
    if (!plan) return;
    setSaving(true);
    try {
      const trip = await createTrip({
        data: {
          name: plan.summary.slice(0, 90),
          startsAt: form.startDate,
          endsAt: form.endDate,
          travellerCount: form.travellers,
          destinationIds: Array.from(
            new Set(plan.days.flatMap((day) => day.destinations.map(slugify))),
          ),
          plannedBudget: plan.estimatedCost.amount,
          currency: plan.estimatedCost.currency,
          itinerary: plan.days.map((day) => ({
            ...day,
            date: form.startDate
              ? addDays(form.startDate, day.dayNumber - 1)
              : undefined,
          })),
        },
      });
      await router.navigate({
        to: "/trips/$tripId",
        params: { tripId: trip.id },
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <AppTopbar title="AI Trip Planner" />
      <div className="grid gap-6 px-4 pb-8 xl:grid-cols-[420px_1fr] lg:px-8">
        <aside className="rounded-2xl border border-border bg-card p-5 shadow-card">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-ocean text-white">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h1 className="font-bold">Trip advisor intake</h1>
              <p className="text-xs text-muted-foreground">
                Backend contract: POST /api/ai/trip-plan
              </p>
            </div>
          </div>
          <div className="mt-5 grid grid-cols-2 gap-2">
            <Button
              type="button"
              variant={mode === "form" ? "default" : "outline"}
              onClick={() => setMode("form")}
            >
              <Sparkles /> Guided form
            </Button>
            <Button
              type="button"
              variant={mode === "chat" ? "default" : "outline"}
              onClick={() => setMode("chat")}
            >
              <MessageCircle /> Chat
            </Button>
          </div>
          <div className="mt-5 grid gap-2">
            {["Route basics", "Preferences", "Constraints", "Preview"].map(
              (label, index) => (
                <button
                  key={label}
                  onClick={() => setStep(index)}
                  disabled={mode === "chat"}
                  className={`flex items-center gap-3 rounded-lg px-3 py-2 text-left text-sm ${step === index ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"}`}
                >
                  <span className="grid h-6 w-6 place-items-center rounded-full bg-white/20 text-xs font-bold">
                    {index + 1}
                  </span>
                  {label}
                </button>
              ),
            )}
          </div>
          <div className="mt-5 rounded-xl bg-primary-soft p-4 text-sm text-primary">
            This form calls the real TripLoop multi-agent backend through a
            TanStack Start server function. Missing or failed backend
            configuration is reported explicitly; no mock plan is substituted.
          </div>
        </aside>

        <main className="rounded-2xl border border-border bg-card p-5 shadow-card">
          {error ? <ErrorState detail={error} /> : null}
          {mode === "chat" ? (
            <PlannerChat
              messages={chatMessages}
              input={chatInput}
              loading={loading}
              hasPlan={Boolean(plan)}
              onInputChange={setChatInput}
              onSubmit={submitChat}
              onOpenPreview={() => {
                setMode("form");
                setStep(3);
              }}
            />
          ) : null}
          {mode === "form" ? (
            <>
              {step === 0 ? <Basics form={form} patch={patch} /> : null}
              {step === 1 ? (
                <Preferences
                  form={form}
                  patch={patch}
                  toggleList={toggleList}
                />
              ) : null}
              {step === 2 ? (
                <Constraints
                  form={form}
                  patch={patch}
                  toggleList={toggleList}
                />
              ) : null}
              {step === 3 ? (
                <Preview
                  plan={plan}
                  form={form}
                  onSave={saveAsTrip}
                  saving={saving}
                />
              ) : null}

              <div className="mt-6 flex items-center justify-between border-t border-border pt-4">
                <Button
                  variant="outline"
                  disabled={step === 0}
                  onClick={() => setStep((current) => Math.max(0, current - 1))}
                >
                  <ChevronLeft /> Back
                </Button>
                {step < 2 ? (
                  <Button onClick={() => setStep((current) => current + 1)}>
                    Next <ChevronRight />
                  </Button>
                ) : step === 2 ? (
                  <Button onClick={submit} disabled={loading}>
                    {loading ? (
                      <Loader2 className="animate-spin" />
                    ) : (
                      <Sparkles />
                    )}{" "}
                    Generate itinerary
                  </Button>
                ) : (
                  <Button asChild variant="outline">
                    <Link to="/trips">My trips</Link>
                  </Button>
                )}
              </div>
            </>
          ) : null}
        </main>
      </div>
    </>
  );
}

/**
 * Chat UI for the planner page.
 *
 * This is presentation-only. The server function behind `onSubmit` is what
 * decides whether a message is conversation or a validated planning workflow.
 */
function PlannerChat({
  messages,
  input,
  loading,
  hasPlan,
  onInputChange,
  onSubmit,
  onOpenPreview,
}: {
  messages: PlannerChatMessage[];
  input: string;
  loading: boolean;
  hasPlan: boolean;
  onInputChange: (value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onOpenPreview: () => void;
}) {
  return (
    <section className="space-y-4">
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div>
          <div className="flex flex-wrap gap-2">
            <Badge>Planner chat</Badge>
            <Badge variant="secondary">CrewAI routed</Badge>
          </div>
          <h2 className="mt-2 text-xl font-bold">Chat with the AI planner</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Ask naturally. If your request is complete, the backend planner
            agents generate a validated preview; otherwise the assistant asks
            for the missing detail.
          </p>
        </div>
        {hasPlan ? (
          <Button type="button" variant="outline" onClick={onOpenPreview}>
            <Sparkles /> Open generated preview
          </Button>
        ) : null}
      </div>

      <div className="max-h-[520px] space-y-3 overflow-y-auto rounded-xl border border-border bg-muted/40 p-4">
        {messages.map((message, index) => (
          <div
            key={`${message.role}-${index}`}
            className={`flex ${
              message.role === "user" ? "justify-end" : "justify-start"
            }`}
          >
            <div
              className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm shadow-soft ${
                message.role === "user"
                  ? "bg-primary text-primary-foreground"
                  : "bg-card text-foreground"
              }`}
            >
              <p className="whitespace-pre-wrap">{message.message}</p>
            </div>
          </div>
        ))}
        {loading ? (
          <div className="flex justify-start">
            <div className="inline-flex items-center gap-2 rounded-2xl bg-card px-4 py-3 text-sm text-muted-foreground shadow-soft">
              <Loader2 className="animate-spin" /> Planner agents are thinking
            </div>
          </div>
        ) : null}
      </div>

      <form onSubmit={onSubmit} className="space-y-3">
        <Textarea
          value={input}
          onChange={(event) => onInputChange(event.target.value)}
          placeholder="Example: Plan a 3-day wildlife and beach trip from Colombo with a $2000 budget"
          className="min-h-28"
        />
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-muted-foreground">
            The chat result still becomes a normal validated itinerary preview
            before you save it.
          </p>
          <Button type="submit" disabled={loading || !input.trim()}>
            {loading ? <Loader2 className="animate-spin" /> : <Send />}
            Send
          </Button>
        </div>
      </form>
    </section>
  );
}

function Basics({
  form,
  patch,
}: {
  form: PlannerRequest;
  patch: (next: Partial<PlannerRequest>) => void;
}) {
  return (
    <section className="space-y-4">
      <h2 className="text-xl font-bold">Route basics</h2>
      <Field label="Starting location">
        <Input
          value={form.startingLocation}
          onChange={(event) => patch({ startingLocation: event.target.value })}
        />
      </Field>
      <div className="grid gap-4 md:grid-cols-3">
        <Field label="Start date">
          <Input
            type="date"
            value={form.startDate ?? ""}
            onChange={(event) => patch({ startDate: event.target.value })}
          />
        </Field>
        <Field label="End date">
          <Input
            type="date"
            value={form.endDate ?? ""}
            onChange={(event) => patch({ endDate: event.target.value })}
          />
        </Field>
        <Field label="Days">
          <Input
            type="number"
            value={form.days ?? 1}
            onChange={(event) => patch({ days: Number(event.target.value) })}
          />
        </Field>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        <Field label="Budget">
          <Input
            type="number"
            value={form.budget}
            onChange={(event) => patch({ budget: Number(event.target.value) })}
          />
        </Field>
        <Field label="Currency">
          <Select
            value={form.currency}
            onValueChange={(currency) =>
              patch({ currency: currency as PlannerRequest["currency"] })
            }
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {["USD", "LKR", "EUR", "GBP", "AUD"].map((currency) => (
                <SelectItem key={currency} value={currency}>
                  {currency}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="Travellers">
          <Input
            type="number"
            value={form.travellers}
            onChange={(event) =>
              patch({ travellers: Number(event.target.value) })
            }
          />
        </Field>
      </div>
    </section>
  );
}

function Preferences({
  form,
  patch,
  toggleList,
}: {
  form: PlannerRequest;
  patch: (next: Partial<PlannerRequest>) => void;
  toggleList: (
    key: "interests" | "foodPreferences" | "avoid" | "mobilityRequirements",
    value: string,
  ) => void;
}) {
  return (
    <section className="space-y-4">
      <h2 className="text-xl font-bold">Preferences</h2>
      <Field label="Interests">
        <ChoiceGrid
          values={interestOptions}
          selected={form.interests}
          onToggle={(value) => toggleList("interests", value)}
        />
      </Field>
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Preferred transport">
          <Input
            value={form.transport}
            onChange={(event) => patch({ transport: event.target.value })}
          />
        </Field>
        <Field label="Accommodation level">
          <Input
            value={form.accommodationLevel}
            onChange={(event) =>
              patch({ accommodationLevel: event.target.value })
            }
          />
        </Field>
      </div>
      <Field label="Food preferences">
        <ChoiceGrid
          values={foodOptions}
          selected={form.foodPreferences}
          onToggle={(value) => toggleList("foodPreferences", value)}
        />
      </Field>
    </section>
  );
}

function Constraints({
  form,
  patch,
  toggleList,
}: {
  form: PlannerRequest;
  patch: (next: Partial<PlannerRequest>) => void;
  toggleList: (
    key: "interests" | "foodPreferences" | "avoid" | "mobilityRequirements",
    value: string,
  ) => void;
}) {
  return (
    <section className="space-y-4">
      <h2 className="text-xl font-bold">Constraints</h2>
      <Field label="Travel pace">
        <Select
          value={form.pace}
          onValueChange={(pace) =>
            patch({ pace: pace as PlannerRequest["pace"] })
          }
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {["relaxed", "balanced", "packed"].map((pace) => (
              <SelectItem key={pace} value={pace}>
                {pace}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>
      <Field label="Mobility requirements">
        <Input
          value={form.mobilityRequirements.join(", ")}
          onChange={(event) =>
            patch({
              mobilityRequirements: event.target.value
                .split(",")
                .map((item) => item.trim())
                .filter(Boolean),
            })
          }
          placeholder="None, limited stairs, wheelchair access..."
        />
      </Field>
      <Field label="Activities to avoid">
        <ChoiceGrid
          values={avoidOptions}
          selected={form.avoid}
          onToggle={(value) => toggleList("avoid", value)}
        />
      </Field>
    </section>
  );
}

function Preview({
  plan,
  form,
  onSave,
  saving,
}: {
  plan?: PlannerResponse;
  form: PlannerRequest;
  onSave: () => void;
  saving: boolean;
}) {
  if (!plan)
    return (
      <EmptyState
        title="No itinerary generated yet"
        detail="Complete the intake and generate a server-side plan preview."
      />
    );
  const mapPoints = plan.days.flatMap((day) =>
    day.destinations.map((destination) => ({
      id: `preview-day-${day.dayNumber}-${destination}`,
      label: destination,
      detail: `Day ${day.dayNumber}`,
    })),
  );
  return (
    <section className="space-y-4">
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div>
          <div className="flex flex-wrap gap-2">
            <Badge>Multi-agent backend</Badge>
            <Badge variant="secondary">
              Budget: {plan.budgetStatus.replaceAll("_", " ")}
            </Badge>
          </div>
          <h2 className="mt-2 text-xl font-bold">
            Generated itinerary preview
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">{plan.summary}</p>
        </div>
        <Button
          onClick={onSave}
          disabled={saving || !plan.requiresConfirmation}
        >
          {saving ? <Loader2 className="animate-spin" /> : <Save />}
          Accept draft and save trip
        </Button>
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        <Metric
          icon={CalendarDays}
          label="Days"
          value={`${plan.days.length}`}
        />
        <Metric icon={Users} label="Travellers" value={`${form.travellers}`} />
        <Metric
          icon={DollarSign}
          label="Estimated cost"
          value={`${plan.estimatedCost.currency} ${plan.estimatedCost.amount}`}
        />
      </div>
      <StaticMap
        title="Generated itinerary route"
        points={mapPoints}
        imageClassName="min-h-[360px]"
        width={1000}
        height={520}
      />
      <div className="space-y-3">
        {plan.days.map((day) => (
          <article
            key={day.dayNumber}
            className="rounded-xl border border-border p-4"
          >
            <h3 className="font-bold">
              Day {day.dayNumber}: {day.title}
            </h3>
            <p className="mt-1 text-sm text-muted-foreground">
              {day.destinations.join(", ")}
            </p>
            <ul className="mt-3 space-y-2 text-sm">
              {day.activities.map((activity) => (
                <li key={activity} className="flex gap-2">
                  <Check className="mt-0.5 h-4 w-4 text-primary" />
                  {activity}
                </li>
              ))}
            </ul>
            {day.transport.length ? (
              <p className="mt-3 text-sm">
                <span className="font-semibold">Transport:</span>{" "}
                {day.transport.join(", ")}
              </p>
            ) : null}
            {day.hotelArea ? (
              <p className="mt-1 text-sm">
                <span className="font-semibold">Hotel area:</span>{" "}
                {day.hotelArea}
              </p>
            ) : null}
            {day.mealSuggestions.length ? (
              <p className="mt-1 text-sm">
                <span className="font-semibold">Meals:</span>{" "}
                {day.mealSuggestions.join(", ")}
              </p>
            ) : null}
            <div className="mt-3 rounded-lg bg-muted p-3 text-sm">
              <p className="font-semibold">
                Estimated cost: {day.estimatedCost.currency}{" "}
                {day.estimatedCost.amount}
              </p>
              <p className="mt-1 flex gap-2 text-muted-foreground">
                <ShieldAlert className="h-4 w-4" />
                {day.riskNotes.join(" ")}
              </p>
            </div>
          </article>
        ))}
      </div>
      <div className="rounded-xl border border-border p-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h3 className="font-bold">Agent workflow events</h3>
            <p className="text-sm text-muted-foreground">
              Typed handoffs completed while validating this draft.
            </p>
          </div>
          <Badge variant="outline">{plan.workflowEvents.length} events</Badge>
        </div>
        <div className="mt-4 space-y-2">
          {plan.workflowEvents.map((event) => (
            <div
              key={event.id}
              className="flex gap-3 rounded-lg bg-muted p-3 text-sm"
            >
              <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <div>
                <p className="font-semibold">
                  {readableAgent(event.fromAgent)} →{" "}
                  {readableAgent(event.toAgent)}
                </p>
                <p className="text-muted-foreground">{event.label}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function readableAgent(value: string) {
  return value
    .replaceAll("_agent", "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function addDays(value: string, offset: number) {
  const date = new Date(`${value}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
}

function slugify(value: string) {
  return value
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

function ChoiceGrid({
  values,
  selected,
  onToggle,
}: {
  values: string[];
  selected: string[];
  onToggle: (value: string) => void;
}) {
  return (
    <div className="grid gap-2 sm:grid-cols-2 md:grid-cols-4">
      {values.map((value) => (
        <label
          key={value}
          className="flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        >
          <Checkbox
            checked={selected.includes(value)}
            onCheckedChange={() => onToggle(value)}
          />
          {value}
        </label>
      ))}
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <Label>{label}</Label>
      {children}
    </div>
  );
}

function Metric({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof CalendarDays;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-xl bg-muted p-4">
      <Icon className="h-5 w-5 text-primary" />
      <p className="mt-2 text-xs text-muted-foreground">{label}</p>
      <p className="font-bold">{value}</p>
    </div>
  );
}
