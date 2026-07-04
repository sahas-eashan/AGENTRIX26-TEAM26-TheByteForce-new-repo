import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { useState, type FormEvent, type ReactNode } from "react";
import { Flag, Loader2, MessageCircle, Search, ThumbsUp } from "lucide-react";
import { z } from "zod";
import { AppTopbar } from "@/components/app-topbar";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "@/components/tourism/state";
import { Rating } from "@/components/tourism/rating";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { createReviewFn, listReviewsFn } from "@/functions/tourism-functions";
import type { Review } from "@/domain/tourism";

const searchSchema = z.object({
  tab: z.enum(["reviews", "posts", "questions"]).catch("reviews"),
  q: z.string().optional(),
  state: z.enum(["ready", "loading", "error"]).catch("ready"),
});

export const Route = createFileRoute("/_app/community")({
  validateSearch: (search) => searchSchema.parse(search),
  loaderDeps: ({ search }) => search,
  loader: async ({ deps }) => {
    const reviews = await listReviewsFn({ data: {} });
    return {
      reviews: reviews.filter(
        (review) =>
          !deps.q ||
          `${review.title} ${review.body} ${review.authorName}`
            .toLowerCase()
            .includes(deps.q.toLowerCase()),
      ),
    };
  },
  head: () => ({ meta: [{ title: "Community — Serendib" }] }),
  component: CommunityPage,
});

const travelPosts = [
  {
    id: "post-rail",
    title: "How I buffered the Kandy-Ella train day",
    author: "Maya S.",
    body: "Keep your Ella hike after 15:00 and carry snacks. The delay was fine because the day was not overloaded.",
    helpful: 18,
  },
  {
    id: "post-galle",
    title: "Galle Fort with kids",
    author: "Nadun F.",
    body: "The maritime museum and shaded lanes worked better than a long rampart walk at noon.",
    helpful: 11,
  },
];

const questions = [
  {
    id: "q-monsoon",
    title: "Is July better for east coast or south coast?",
    body: "For calmer beach days, the east coast is usually easier in July. Keep south coast as a short culture/food stop.",
    answers: 3,
  },
  {
    id: "q-safari",
    title: "Can I do Yala from Ella in one day?",
    body: "Possible, but tiring. The planner should keep a night near Tissa or Yala for dawn safari.",
    answers: 2,
  },
];

function CommunityPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { reviews } = Route.useLoaderData();
  const [draft, setDraft] = useState({
    targetId: "dest-sigiriya",
    rating: 5,
    title: "",
    body: "",
  });
  const [pending, setPending] = useState(false);
  const createReview = useServerFn(createReviewFn);

  const setSearch = (patch: Partial<typeof search>) =>
    navigate({ search: (previous) => ({ ...previous, ...patch }) });

  async function submitReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    try {
      await createReview({
        data: {
          targetType: "destination",
          targetId: draft.targetId,
          rating: draft.rating,
          title: draft.title,
          body: draft.body,
        },
      });
      setDraft({ targetId: "dest-sigiriya", rating: 5, title: "", body: "" });
      await navigate({
        search: (previous) => ({ ...previous, tab: "reviews", state: "ready" }),
      });
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <AppTopbar title="Community" />
      <div className="space-y-5 px-4 pb-8 lg:px-8">
        <div className="flex gap-2 overflow-x-auto">
          {(["reviews", "posts", "questions"] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setSearch({ tab })}
              className={`rounded-lg px-4 py-2 text-sm font-semibold capitalize ${search.tab === tab ? "bg-primary text-primary-foreground shadow-pop" : "border border-border bg-card text-muted-foreground"}`}
            >
              {tab === "posts" ? "Travel posts" : tab}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 rounded-xl border border-border bg-card px-3 py-2 shadow-soft">
          <Search className="h-4 w-4 text-muted-foreground" />
          <Input
            value={search.q ?? ""}
            onChange={(event) => setSearch({ q: event.target.value })}
            placeholder="Search reviews, posts or questions"
            className="border-0 shadow-none focus-visible:ring-0"
          />
        </div>

        {search.state === "loading" ? (
          <LoadingSkeleton label="Loading community feed" />
        ) : null}
        {search.state === "error" ? (
          <ErrorState
            title="Community feed error state"
            detail="This demonstrates the error state surface for future backend failures."
          />
        ) : null}

        {search.tab === "reviews" && search.state === "ready" ? (
          <div className="grid gap-5 xl:grid-cols-[1fr_380px]">
            <div className="grid gap-4 lg:grid-cols-2">
              {reviews.length ? (
                reviews.map((review) => (
                  <ReviewCard key={review.id} review={review} />
                ))
              ) : (
                <EmptyState
                  title="No reviews found"
                  detail="Try another search or create the first review."
                />
              )}
            </div>
            <form
              onSubmit={submitReview}
              className="rounded-xl border border-border bg-card p-5 shadow-card"
            >
              <h2 className="font-bold">Create review</h2>
              <div className="mt-4 space-y-3">
                <Field label="Target ID">
                  <Input
                    value={draft.targetId}
                    onChange={(event) =>
                      setDraft((current) => ({
                        ...current,
                        targetId: event.target.value,
                      }))
                    }
                  />
                </Field>
                <Field label="Rating">
                  <Input
                    type="number"
                    min={1}
                    max={5}
                    value={draft.rating}
                    onChange={(event) =>
                      setDraft((current) => ({
                        ...current,
                        rating: Number(event.target.value),
                      }))
                    }
                  />
                </Field>
                <Field label="Title">
                  <Input
                    value={draft.title}
                    onChange={(event) =>
                      setDraft((current) => ({
                        ...current,
                        title: event.target.value,
                      }))
                    }
                  />
                </Field>
                <Field label="Review">
                  <Textarea
                    value={draft.body}
                    onChange={(event) =>
                      setDraft((current) => ({
                        ...current,
                        body: event.target.value,
                      }))
                    }
                  />
                </Field>
              </div>
              <Button
                className="mt-4 w-full"
                disabled={
                  pending || draft.title.length < 3 || draft.body.length < 10
                }
              >
                {pending ? (
                  <Loader2 className="animate-spin" />
                ) : (
                  <MessageCircle />
                )}{" "}
                Publish review
              </Button>
            </form>
          </div>
        ) : null}

        {search.tab === "posts" && search.state === "ready" ? (
          <div className="grid gap-4 lg:grid-cols-2">
            {travelPosts.map((post) => (
              <article
                key={post.id}
                className="rounded-xl border border-border bg-card p-5 shadow-card"
              >
                <Badge variant="secondary">Travel post</Badge>
                <h2 className="mt-3 font-bold">{post.title}</h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  {post.body}
                </p>
                <div className="mt-4 flex items-center justify-between text-sm">
                  <span>{post.author}</span>
                  <Button variant="outline" size="sm">
                    <ThumbsUp /> Helpful {post.helpful}
                  </Button>
                </div>
              </article>
            ))}
          </div>
        ) : null}

        {search.tab === "questions" && search.state === "ready" ? (
          <div className="grid gap-4 lg:grid-cols-2">
            {questions.map((question) => (
              <article
                key={question.id}
                className="rounded-xl border border-border bg-card p-5 shadow-card"
              >
                <Badge variant="secondary">Question</Badge>
                <h2 className="mt-3 font-bold">{question.title}</h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  {question.body}
                </p>
                <Button className="mt-4" variant="outline" size="sm">
                  {question.answers} answers
                </Button>
              </article>
            ))}
          </div>
        ) : null}
      </div>
    </>
  );
}

function ReviewCard({ review }: { review: Review }) {
  return (
    <article className="rounded-xl border border-border bg-card p-5 shadow-card">
      {review.photos[0] ? (
        <img
          src={review.photos[0]}
          alt=""
          className="mb-4 h-36 w-full rounded-lg object-cover"
          loading="lazy"
        />
      ) : null}
      <Rating value={review.rating} />
      <h2 className="mt-2 font-bold">{review.title}</h2>
      <p className="mt-1 text-sm text-muted-foreground">{review.body}</p>
      <div className="mt-4 flex items-center justify-between text-sm">
        <span>{review.authorName}</span>
        <div className="flex gap-2">
          <Button variant="outline" size="sm">
            <ThumbsUp /> Helpful {review.helpfulCount}
          </Button>
          <Button variant="ghost" size="sm">
            <Flag /> Report
          </Button>
        </div>
      </div>
    </article>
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
