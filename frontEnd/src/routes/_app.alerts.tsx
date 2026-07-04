import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { AppTopbar } from "@/components/app-topbar";
import { AlertCard } from "@/components/tourism/cards";
import {
  FilterPanel,
  FilterSelect,
  SearchBar,
} from "@/components/tourism/filter-controls";
import { listAlertsFn } from "@/functions/tourism-functions";

const searchSchema = z.object({
  severity: z.string().optional(),
  category: z.string().optional(),
  location: z.string().optional(),
});

export const Route = createFileRoute("/_app/alerts")({
  validateSearch: (search) => searchSchema.parse(search),
  loaderDeps: ({ search }) => search,
  loader: ({ deps }) => listAlertsFn({ data: deps }),
  head: () => ({ meta: [{ title: "Alerts and Travel Safety — Serendib" }] }),
  component: AlertsPage,
});

function AlertsPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const alerts = Route.useLoaderData();
  const setSearch = (patch: Partial<typeof search>) =>
    navigate({ search: (previous) => ({ ...previous, ...patch }) });
  return (
    <>
      <AppTopbar title="Alerts and Travel Safety" />
      <div className="space-y-4 px-4 pb-8 lg:px-8">
        <div className="rounded-xl border border-border bg-card p-4 text-sm text-muted-foreground shadow-card">
          All alert information in this local MVP is clearly marked as mock
          demonstration data.
        </div>
        <SearchBar
          value={search.location ?? ""}
          onChange={(location) => setSearch({ location })}
          placeholder="Filter by location"
        />
        <FilterPanel>
          <FilterSelect
            label="Severity"
            value={search.severity}
            options={["info", "watch", "warning", "critical"]}
            onChange={(severity) => setSearch({ severity })}
          />
          <FilterSelect
            label="Category"
            value={search.category}
            options={["weather", "transport", "attraction", "safety"]}
            onChange={(category) => setSearch({ category })}
          />
        </FilterPanel>
        <div className="space-y-4">
          {alerts.map((alert) => (
            <AlertCard key={alert.id} alert={alert} />
          ))}
        </div>
      </div>
    </>
  );
}
