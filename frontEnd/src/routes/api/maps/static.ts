import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { serverEnv } from "@/server/env.server";

type ResolvedPoint = {
  label: string;
  lat: number;
  lng: number;
};

type GeocodeResponse = {
  results?: Array<{
    lat?: number;
    lon?: number;
    formatted?: string;
  }>;
};

const pointSchema = z.object({
  label: z.string().min(1).max(100),
  lat: z.number().min(-90).max(90).optional(),
  lng: z.number().min(-180).max(180).optional(),
});

const geocodeCache = new Map<string, ResolvedPoint | undefined>();

export const Route = createFileRoute("/api/maps/static")({
  server: {
    handlers: {
      GET: async ({ request }) => {
        const apiKey = serverEnv("GEOAPIFY_API_KEY");
        if (!apiKey) {
          return Response.json(
            { error: "GEOAPIFY_API_KEY is required for maps" },
            { status: 503 },
          );
        }

        try {
          const url = new URL(request.url);
          const requestedPoints = parseRequestedPoints(url);
          const points = await resolvePoints(requestedPoints, apiKey);
          if (!points.length) {
            return Response.json(
              { error: "No map points could be resolved" },
              { status: 422 },
            );
          }

          const upstream = await fetchWithTimeout(
            buildGeoapifyStaticMapUrl({
              apiKey,
              points,
              width: clampDimension(url.searchParams.get("width"), 960),
              height: clampDimension(url.searchParams.get("height"), 620),
            }),
          );
          if (!upstream.ok) {
            return Response.json(
              { error: "Map provider could not generate the image" },
              { status: upstream.status },
            );
          }

          return new Response(upstream.body, {
            status: 200,
            headers: {
              "Cache-Control": "public, max-age=900",
              "Content-Type":
                upstream.headers.get("Content-Type") ?? "image/png",
            },
          });
        } catch (error) {
          return Response.json(
            {
              error:
                error instanceof Error
                  ? error.message
                  : "Invalid static map request",
            },
            { status: 400 },
          );
        }
      },
    },
  },
});

function parseRequestedPoints(url: URL) {
  const raw = url.searchParams.get("points");
  if (!raw) throw new Error("points query parameter is required");
  const parsed = z.array(pointSchema).min(1).max(10).parse(JSON.parse(raw));
  return parsed;
}

async function resolvePoints(
  points: Array<z.infer<typeof pointSchema>>,
  apiKey: string,
) {
  const resolved: ResolvedPoint[] = [];
  const seen = new Set<string>();
  for (const point of points) {
    const next =
      point.lat != null && point.lng != null
        ? { label: point.label, lat: point.lat, lng: point.lng }
        : await geocodeSriLankaLabel(point.label, apiKey);
    if (!next) continue;
    const key = `${next.lat.toFixed(5)},${next.lng.toFixed(5)}`;
    if (!seen.has(key)) {
      resolved.push(next);
      seen.add(key);
    }
  }
  return resolved;
}

async function geocodeSriLankaLabel(label: string, apiKey: string) {
  const cacheKey = label.toLowerCase();
  if (geocodeCache.has(cacheKey)) return geocodeCache.get(cacheKey);

  const params = new URLSearchParams({
    text: label.toLowerCase().includes("sri lanka")
      ? label
      : `${label}, Sri Lanka`,
    filter: "countrycode:lk",
    limit: "1",
    format: "json",
    apiKey,
  });
  const response = await fetchWithTimeout(
    `https://api.geoapify.com/v1/geocode/search?${params.toString()}`,
    5000,
  );
  if (!response.ok) {
    geocodeCache.set(cacheKey, undefined);
    return undefined;
  }
  const data = (await response.json()) as GeocodeResponse;
  const result = data.results?.[0];
  const resolved =
    result?.lat != null && result.lon != null
      ? {
          label: result.formatted ?? label,
          lat: result.lat,
          lng: result.lon,
        }
      : undefined;
  geocodeCache.set(cacheKey, resolved);
  return resolved;
}

function buildGeoapifyStaticMapUrl({
  apiKey,
  points,
  width,
  height,
}: {
  apiKey: string;
  points: ResolvedPoint[];
  width: number;
  height: number;
}) {
  const params = new URLSearchParams({
    style: "osm-bright",
    width: String(width),
    height: String(height),
    format: "png",
    scaleFactor: "2",
    apiKey,
  });
  params.set(
    "marker",
    points
      .map(
        (point, index) =>
          `lonlat:${coord(point.lng)},${coord(point.lat)};type:material;color:#0f766e;size:56;text:${index + 1};contentcolor:#ffffff;contentsize:22;whitecircle:no`,
      )
      .join("|"),
  );

  if (points.length === 1) {
    params.set(
      "center",
      `lonlat:${coord(points[0].lng)},${coord(points[0].lat)}`,
    );
    params.set("zoom", "12");
  } else {
    params.set(
      "geometry",
      `polyline:${points.map((point) => `${coord(point.lng)},${coord(point.lat)}`).join(",")};linecolor:#0f766e;linewidth:5;lineopacity:0.75`,
    );
  }

  return `https://maps.geoapify.com/v1/staticmap?${params.toString()}`;
}

function clampDimension(value: string | null, fallback: number) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return fallback;
  return Math.max(320, Math.min(1400, Math.round(parsed)));
}

function coord(value: number) {
  return value.toFixed(6);
}

async function fetchWithTimeout(url: string, timeoutMs = 8000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}
