import { useEffect, useState } from "react";
import { useRouter } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { Check, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { SavedItem } from "@/domain/tourism";
import { addItemToTripFn } from "@/functions/tourism-functions";

/**
 * Add a catalogue item to the user's draft trip.
 *
 * `defaultAdded` lets pages such as the map render already-added items as
 * complete immediately after loader data comes back, while fresh clicks still
 * use the same server mutation and route invalidation path.
 */
export function AddToTripButton({
  itemType,
  itemId,
  label = "Add to trip",
  className,
  defaultAdded = false,
}: {
  itemType: SavedItem["itemType"];
  itemId: string;
  label?: string;
  className?: string;
  defaultAdded?: boolean;
}) {
  const [pending, setPending] = useState(false);
  const [added, setAdded] = useState(defaultAdded);
  const router = useRouter();
  const addItemToTrip = useServerFn(addItemToTripFn);

  useEffect(() => {
    if (defaultAdded) setAdded(true);
  }, [defaultAdded]);

  async function add() {
    if (added) return;
    setPending(true);
    try {
      await addItemToTrip({ data: { itemType, itemId } });
      setAdded(true);
      await router.invalidate();
    } finally {
      setPending(false);
    }
  }

  return (
    <Button
      type="button"
      className={className}
      variant="outline"
      size="sm"
      disabled={pending || added}
      onClick={add}
    >
      {added ? <Check /> : <Plus />}{" "}
      {pending ? "Adding" : added ? "Added" : label}
    </Button>
  );
}
