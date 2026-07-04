import { Star } from "lucide-react";

export function Rating({
  value,
  compact = false,
}: {
  value: number;
  compact?: boolean;
}) {
  return (
    <span className="inline-flex items-center gap-1 text-sm font-semibold">
      <Star className="h-4 w-4 fill-amber-400 text-amber-400" />
      {value.toFixed(1)}
      {!compact ? (
        <span className="text-xs font-normal text-muted-foreground">
          rating
        </span>
      ) : null}
    </span>
  );
}
