import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { AppTopbar } from "@/components/app-topbar";
import { ExperienceCard } from "@/components/tourism/cards";
import {
  FilterPanel,
  FilterSelect,
  SearchBar,
} from "@/components/tourism/filter-controls";
import {
  getSavedItemsFn,
  listExperiencesFn,
} from "@/functions/tourism-functions";

const searchSchema = z.object({
  q: z.string().optional(),
  category: z.string().optional(),
  difficulty: z.string().optional(),
  weatherDependency: z.string().optional(),
});

export const Route = createFileRoute("/_app/experiences")({
  validateSearch: (search) => searchSchema.parse(search),
  loaderDeps: ({ search }) => search,
  loader: async ({ deps }) => {
    const [experiences, savedItems] = await Promise.all([
      listExperiencesFn({ data: deps }),
      getSavedItemsFn(),
    ]);
    return { experiences, savedItems };
  },
  head: () => ({ meta: [{ title: "Experiences — Serendib" }] }),
  component: ExperiencesPage,
});

function ExperiencesPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { experiences, savedItems } = Route.useLoaderData();
  const setSearch = (patch: Partial<typeof search>) =>
    navigate({ search: (previous) => ({ ...previous, ...patch }) });

  return (
    <>
      <AppTopbar title="Experiences" />
      <div className="space-y-4 px-4 pb-8 lg:px-8">
        <SearchBar
          value={search.q ?? ""}
          onChange={(q) => setSearch({ q })}
          placeholder="Search safaris, rail, food, surf or culture"
        />
        <FilterPanel>
          <FilterSelect
            label="Category"
            value={search.category}
            options={[
              "Culture",
              "Wildlife",
              "Food",
              "Adventure",
              "Wellness",
              "Coast",
              "Rail",
            ]}
            onChange={(category) => setSearch({ category })}
          />
          <FilterSelect
            label="Difficulty"
            value={search.difficulty}
            options={["Easy", "Moderate", "Challenging"]}
            onChange={(difficulty) => setSearch({ difficulty })}
          />
          <FilterSelect
            label="Weather dependency"
            value={search.weatherDependency}
            options={["Low", "Medium", "High"]}
            onChange={(weatherDependency) => setSearch({ weatherDependency })}
          />
        </FilterPanel>
        <div className="grid gap-4 lg:grid-cols-2">
          {experiences.map((experience) => (
            <ExperienceCard
              key={experience.id}
              experience={experience}
              savedItems={savedItems}
            />
          ))}
        </div>
      </div>
    </>
  );
}
