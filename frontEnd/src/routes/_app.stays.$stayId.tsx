import { createFileRoute } from "@tanstack/react-router";
import { AppTopbar } from "@/components/app-topbar";
import { EmptyState } from "@/components/tourism/state";
import { Rating } from "@/components/tourism/rating";
import { SaveButton } from "@/components/tourism/save-button";
import { AddToTripButton } from "@/components/tourism/add-to-trip-button";
import { Button } from "@/components/ui/button";
import { getHotelFn, getSavedItemsFn } from "@/functions/tourism-functions";
import { fallbackImageFor } from "@/lib/fallback-images";

export const Route = createFileRoute("/_app/stays/$stayId")({
  loader: async ({ params }) => {
    const [hotel, savedItems] = await Promise.all([
      getHotelFn({ data: { id: params.stayId } }),
      getSavedItemsFn(),
    ]);
    return { hotel, savedItems };
  },
  component: StayDetails,
});

function StayDetails() {
  const { hotel, savedItems } = Route.useLoaderData();
  if (!hotel) {
    return (
      <>
        <AppTopbar title="Stay" />
        <div className="px-4 pb-8 lg:px-8">
          <EmptyState
            title="Stay not found"
            detail="This accommodation is not in the local catalogue."
          />
        </div>
      </>
    );
  }
  return (
    <>
      <AppTopbar title={hotel.name} />
      <div className="px-4 pb-8 lg:px-8">
        <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-card">
          <img
            src={
              hotel.image ?? fallbackImageFor(`${hotel.name} ${hotel.location}`)
            }
            alt={hotel.name}
            className="h-72 w-full object-cover"
          />
          <div className="p-6">
            {hotel.rating ? (
              <Rating value={hotel.rating} />
            ) : (
              <span className="text-sm text-muted-foreground">
                No reviews yet
              </span>
            )}
            <h1 className="mt-3 text-3xl font-bold">{hotel.name}</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              {hotel.summary ?? "Summary unavailable from external providers."}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              {hotel.facilities.map((facility) => (
                <span
                  key={facility}
                  className="rounded-md bg-muted px-2 py-1 text-xs"
                >
                  {facility}
                </span>
              ))}
            </div>
            <div className="mt-5 flex gap-2">
              <SaveButton
                itemType="hotel"
                itemId={hotel.id}
                saved={savedItems.some(
                  (item) =>
                    item.itemType === "hotel" && item.itemId === hotel.id,
                )}
              />
              <AddToTripButton itemType="hotel" itemId={hotel.id} />
              <Button variant="outline">Request booking proposal</Button>
            </div>
          </div>
        </section>
      </div>
    </>
  );
}
