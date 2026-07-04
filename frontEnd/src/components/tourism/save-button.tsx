import { useState } from "react";
import { useRouter } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { Heart } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { SavedItem } from "@/domain/tourism";
import { saveItemFn, unsaveItemFn } from "@/functions/tourism-functions";

export function SaveButton({
  itemType,
  itemId,
  saved,
  compact = false,
}: {
  itemType: SavedItem["itemType"];
  itemId: string;
  saved: boolean;
  compact?: boolean;
}) {
  const [isSaved, setIsSaved] = useState(saved);
  const [pending, setPending] = useState(false);
  const router = useRouter();
  const saveItem = useServerFn(saveItemFn);
  const unsaveItem = useServerFn(unsaveItemFn);

  async function toggle() {
    setPending(true);
    try {
      if (isSaved) {
        await unsaveItem({ data: { itemType, itemId } });
        setIsSaved(false);
      } else {
        await saveItem({ data: { itemType, itemId } });
        setIsSaved(true);
      }
      await router.invalidate();
    } finally {
      setPending(false);
    }
  }

  return (
    <Button
      type="button"
      variant={isSaved ? "default" : "outline"}
      size={compact ? "icon" : "sm"}
      onClick={toggle}
      disabled={pending}
      aria-label={isSaved ? "Remove saved item" : "Save item"}
      className={compact ? "rounded-lg" : ""}
    >
      <Heart className={isSaved ? "fill-current" : ""} />
      {!compact ? (isSaved ? "Saved" : "Save") : null}
    </Button>
  );
}
