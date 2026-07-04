import { useMemo, useState } from "react";
import { MapPin } from "lucide-react";
import { fallbackImageFor } from "@/lib/fallback-images";
import type { MapPoint } from "@/lib/map-points";

type StaticMapProps = {
  title: string;
  points: MapPoint[];
  className?: string;
  imageClassName?: string;
  width?: number;
  height?: number;
  showList?: boolean;
};

function validPoints(points: MapPoint[]) {
  const seen = new Set<string>();
  return points
    .filter((point) => point.label.trim())
    .filter((point) => {
      const key =
        point.lat != null && point.lng != null
          ? `${point.lat.toFixed(5)},${point.lng.toFixed(5)}`
          : point.label.toLowerCase();
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .slice(0, 10);
}

export function StaticMap({
  title,
  points,
  className = "",
  imageClassName = "h-full min-h-80",
  width = 960,
  height = 620,
  showList = true,
}: StaticMapProps) {
  const [failed, setFailed] = useState(false);
  const normalizedPoints = useMemo(() => validPoints(points), [points]);
  const mapUrl = useMemo(() => {
    if (!normalizedPoints.length) return undefined;
    const params = new URLSearchParams({
      width: String(width),
      height: String(height),
      points: JSON.stringify(
        normalizedPoints.map((point) => ({
          label: point.label,
          lat: point.lat,
          lng: point.lng,
        })),
      ),
    });
    return `/api/maps/static?${params.toString()}`;
  }, [height, normalizedPoints, width]);

  if (!mapUrl || failed) {
    const fallback = fallbackImageFor(normalizedPoints[0]?.label ?? title);
    return (
      <div
        className={`relative overflow-hidden rounded-xl border border-border bg-card ${className}`}
      >
        <img
          src={fallback}
          alt={`${title} visual fallback`}
          className={`w-full object-cover ${imageClassName}`}
          loading="lazy"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-black/65 via-black/10 to-transparent" />
        <div className="absolute bottom-4 left-4 right-4 rounded-xl bg-white/90 p-4 shadow-pop backdrop-blur">
          <div className="flex items-center gap-2 text-primary">
            <MapPin className="h-4 w-4" />
            <p className="text-sm font-semibold">Map unavailable</p>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            Add GEOAPIFY_API_KEY to load the real route map.
          </p>
        </div>
      </div>
    );
  }

  return (
    <figure
      className={`relative overflow-hidden rounded-xl border border-border bg-card ${className}`}
    >
      <img
        src={mapUrl}
        alt={`${title} map`}
        className={`w-full object-cover ${imageClassName}`}
        loading="lazy"
        onError={() => setFailed(true)}
      />
      <figcaption className="absolute bottom-2 right-2 rounded-md bg-white/90 px-2 py-1 text-[10px] text-muted-foreground shadow-soft">
        Powered by Geoapify · © OpenStreetMap contributors
      </figcaption>
      {showList ? (
        <div className="absolute left-4 top-4 max-w-[min(360px,calc(100%-2rem))] rounded-xl bg-white/92 p-3 shadow-pop backdrop-blur">
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">
            Planned map points
          </p>
          <ol className="mt-2 space-y-1 text-sm">
            {normalizedPoints.slice(0, 5).map((point, index) => (
              <li key={`${point.id}-${index}`} className="flex gap-2">
                <span className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-primary text-xs font-bold text-primary-foreground">
                  {index + 1}
                </span>
                <span className="line-clamp-1">{point.label}</span>
              </li>
            ))}
          </ol>
        </div>
      ) : null}
    </figure>
  );
}
