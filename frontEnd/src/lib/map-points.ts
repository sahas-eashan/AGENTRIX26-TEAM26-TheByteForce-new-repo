import type { Destination, Trip } from "@/domain/tourism";

export type MapPoint = {
  id: string;
  label: string;
  detail?: string;
  lat?: number;
  lng?: number;
};

function normalize(value: string) {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function destinationMatches(destination: Destination, value: string) {
  const target = normalize(value);
  if (!target) return false;
  const candidates = [
    destination.id,
    destination.slug,
    destination.name,
    destination.region,
    destination.province,
  ].map(normalize);
  return candidates.some(
    (candidate) =>
      candidate === target ||
      candidate.includes(target) ||
      target.includes(candidate),
  );
}

export function destinationPoint(destination: Destination): MapPoint {
  return {
    id: destination.id,
    label: destination.name,
    detail: destination.summary ?? destination.region,
    lat: destination.location.lat,
    lng: destination.location.lng,
  };
}

export function tripMapPoints(
  trip: Trip,
  destinations: Destination[],
): MapPoint[] {
  const values = [
    ...trip.destinationIds,
    ...trip.itinerary.flatMap((day) => [
      day.title,
      ...day.destinationIds,
      ...day.activities.map((activity) => activity.location || activity.title),
    ]),
  ];
  const points: MapPoint[] = [];
  const seen = new Set<string>();

  for (const value of values) {
    const label = value.trim();
    if (!label || seen.has(normalize(label))) continue;
    const destination = destinations.find((item) =>
      destinationMatches(item, label),
    );
    const point = destination
      ? destinationPoint(destination)
      : {
          id: `planned-${normalize(label).replaceAll(" ", "-")}`,
          label,
          detail: "Planned itinerary location",
        };
    const key =
      point.lat != null && point.lng != null
        ? `${point.lat.toFixed(5)},${point.lng.toFixed(5)}`
        : normalize(point.label);
    if (!seen.has(key)) {
      points.push(point);
      seen.add(key);
      seen.add(normalize(label));
    }
  }

  return points.slice(0, 10);
}
