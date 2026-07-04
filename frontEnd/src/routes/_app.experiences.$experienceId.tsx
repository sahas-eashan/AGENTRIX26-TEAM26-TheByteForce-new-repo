import { createFileRoute, Link } from "@tanstack/react-router";
import { AppTopbar } from "@/components/app-topbar";
import { EmptyState } from "@/components/tourism/state";
import { Rating } from "@/components/tourism/rating";
import { SaveButton } from "@/components/tourism/save-button";
import { AddToTripButton } from "@/components/tourism/add-to-trip-button";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { fallbackImageFor } from "@/lib/fallback-images";
import {
  getExperienceFn,
  getSavedItemsFn,
} from "@/functions/tourism-functions";

export const Route = createFileRoute("/_app/experiences/$experienceId")({
  loader: async ({ params }) => {
    const [experience, savedItems] = await Promise.all([
      getExperienceFn({ data: { id: params.experienceId } }),
      getSavedItemsFn(),
    ]);
    return { experience, savedItems };
  },
  component: ExperienceDetails,
});

function ExperienceDetails() {
  const { experience, savedItems } = Route.useLoaderData();
  if (!experience) {
    return (
      <>
        <AppTopbar title="Experience" />
        <div className="px-4 pb-8 lg:px-8">
          <EmptyState
            title="Experience not found"
            detail="This activity is not in the local catalogue."
          />
        </div>
      </>
    );
  }
  return (
    <>
      <AppTopbar title={experience.title} />
      <div className="px-4 pb-8 lg:px-8">
        <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-card">
          <img
            src={experience.image ?? fallbackImageFor(experience.title)}
            alt={experience.title}
            className="h-72 w-full object-cover"
          />
          <div className="p-6">
            <div className="flex flex-wrap items-center gap-2">
              <Badge>{experience.category}</Badge>
              {experience.rating ? (
                <Rating value={experience.rating} />
              ) : (
                <span className="text-sm text-muted-foreground">
                  No reviews yet
                </span>
              )}
            </div>
            <h1 className="mt-3 text-3xl font-bold">{experience.title}</h1>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
              {experience.description ??
                "Description unavailable from external providers."}
            </p>
            <div className="mt-5 grid gap-3 md:grid-cols-4">
              <Info
                label="Duration"
                value={experience.duration ?? "Duration unavailable"}
              />
              <Info
                label="Difficulty"
                value={experience.difficulty ?? "Difficulty unavailable"}
              />
              <Info
                label="Weather"
                value={
                  experience.weatherDependency ??
                  "Weather dependency unavailable"
                }
              />
              <Info
                label="Price"
                value={
                  experience.price
                    ? `${experience.price.currency} ${experience.price.amount}`
                    : "Price unavailable"
                }
              />
            </div>
            <div className="mt-5 flex flex-wrap gap-2">
              <SaveButton
                itemType="experience"
                itemId={experience.id}
                saved={savedItems.some(
                  (item) =>
                    item.itemType === "experience" &&
                    item.itemId === experience.id,
                )}
              />
              <AddToTripButton itemType="experience" itemId={experience.id} />
              <Button asChild variant="outline">
                <Link to="/planner">Plan around this</Link>
              </Button>
            </div>
          </div>
        </section>
      </div>
    </>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-muted p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="font-semibold">{value}</p>
    </div>
  );
}
