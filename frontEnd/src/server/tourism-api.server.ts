import type {
  Destination,
  Event,
  Experience,
  Hotel,
  Restaurant,
  TourismCategory,
} from "@/domain/tourism";
import {
  filterDestinations,
  filterEvents,
  filterExperiences,
  filterHotels,
  filterRestaurants,
  type DestinationFilters,
  type EventFilters,
  type ExperienceFilters,
  type HotelFilters,
  type RestaurantFilters,
} from "@/services/tourism-filters";
import { cacheTtl, tourismCache } from "@/server/tourism-cache.server";
import { serverEnv } from "@/server/env.server";

type ProviderName =
  | "geoapify"
  | "overpass"
  | "wikipedia"
  | "wikimedia"
  | "pexels"
  | "ticketmaster"
  | "predicthq"
  | "local"
  | "open-meteo";

type ProviderMeta = {
  provider: ProviderName;
  providerId: string;
  sourceUrl?: string;
};

type GeoFeature = {
  properties?: Record<string, unknown>;
  geometry?: {
    coordinates?: [number, number];
  };
};

type OverpassElement = {
  id: number;
  lat?: number;
  lon?: number;
  center?: { lat?: number; lon?: number };
  tags?: Record<string, string>;
};

const sriLankaRect = "79.3,9.9,82.1,5.8";
const sriLankaCenter = { lat: 7.8731, lng: 80.7718 };
const requestTimeoutMs = 6500;
const enrichmentLimit = 8;
const destinationEnrichmentLimit = 48;
const enrichmentConcurrency = 2;

function slugify(value: string) {
  return value
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 100);
}

function asString(value: unknown) {
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function asNumber(value: unknown) {
  return typeof value === "number" && Number.isFinite(value)
    ? value
    : undefined;
}

function unique<T>(items: T[]) {
  return Array.from(new Set(items));
}

async function mapWithConcurrency<T, R>(
  items: T[],
  concurrency: number,
  mapper: (item: T, index: number) => Promise<R>,
) {
  const results = new Array<R>(items.length);
  let nextIndex = 0;
  const workers = Array.from(
    { length: Math.min(concurrency, items.length) },
    async () => {
      while (nextIndex < items.length) {
        const index = nextIndex;
        nextIndex += 1;
        const item = items[index];
        if (item !== undefined) results[index] = await mapper(item, index);
      }
    },
  );
  await Promise.all(workers);
  return results;
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), requestTimeoutMs);
  try {
    const response = await fetch(url, { ...init, signal: controller.signal });
    if (response.status === 429)
      throw new Error(`Rate limited by provider: ${sanitizeProviderUrl(url)}`);
    if (!response.ok)
      throw new Error(
        `Provider returned ${response.status}: ${sanitizeProviderUrl(url)}`,
      );
    return (await response.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

async function safe<T>(loader: () => Promise<T>, fallback: T): Promise<T> {
  try {
    return await loader();
  } catch (error) {
    console.warn(safeErrorMessage(error));
    return fallback;
  }
}

function sanitizeProviderUrl(value: string) {
  try {
    const url = new URL(value);
    for (const key of Array.from(url.searchParams.keys())) {
      if (/key|token|secret|apikey/i.test(key)) {
        url.searchParams.set(key, "[REDACTED]");
      }
    }
    return url.toString();
  } catch {
    return "[unparseable provider URL]";
  }
}

function safeErrorMessage(error: unknown) {
  const message = error instanceof Error ? error.message : String(error);
  return message.replace(
    /(api[_-]?key|apikey|token|secret)=([^&\s]+)/gi,
    "$1=[REDACTED]",
  );
}

function geoUrl(categories: string, limit: number) {
  const apiKey = serverEnv("GEOAPIFY_API_KEY");
  if (!apiKey) return undefined;
  const params = new URLSearchParams({
    categories,
    filter: `rect:${sriLankaRect}`,
    limit: String(limit),
    apiKey,
  });
  return `https://api.geoapify.com/v2/places?${params.toString()}`;
}

async function geoapifyPlaces(categories: string, limit = 30) {
  const url = geoUrl(categories, limit);
  if (!url) return [];
  const data = await fetchJson<{ features?: GeoFeature[] }>(url);
  return data.features ?? [];
}

async function overpassPlaces(selector: string, limit = 30) {
  const query = `
    [out:json][timeout:25];
    area["ISO3166-1"="LK"][admin_level=2]->.searchArea;
    (
      node[${selector}](area.searchArea);
      way[${selector}](area.searchArea);
      relation[${selector}](area.searchArea);
    );
    out center ${limit};
  `;
  const body = new URLSearchParams({ data: query });
  const data = await fetchJson<{ elements?: OverpassElement[] }>(
    "https://overpass-api.de/api/interpreter",
    { method: "POST", body },
  );
  return data.elements ?? [];
}

async function wikipediaSummary(query: string) {
  const searchParams = new URLSearchParams({
    action: "query",
    list: "search",
    srsearch: `${query} Sri Lanka`,
    format: "json",
    origin: "*",
    srlimit: "1",
  });
  const search = await fetchJson<{
    query?: { search?: Array<{ title: string }> };
  }>(`https://en.wikipedia.org/w/api.php?${searchParams.toString()}`, {
    headers: { "Api-User-Agent": "SerendibAITravel/1.0" },
  });
  const title = search.query?.search?.[0]?.title ?? query;
  const summary = await fetchJson<{
    extract?: string;
    content_urls?: { desktop?: { page?: string } };
    thumbnail?: { source?: string };
  }>(
    `https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(title)}`,
    { headers: { "Api-User-Agent": "SerendibAITravel/1.0" } },
  );
  return {
    summary: summary.extract,
    image: summary.thumbnail?.source,
    sourceUrl: summary.content_urls?.desktop?.page,
  };
}

function wikipediaPageUrl(title: string) {
  return `https://en.wikipedia.org/wiki/${encodeURIComponent(title).replace(/%20/g, "_")}`;
}

function normalizeTitle(value: string) {
  return value.toLowerCase().replace(/_/g, " ").replace(/\s+/g, " ").trim();
}

const wikipediaTitlesByDestination: Record<string, string> = {
  "Temple of the Sacred Tooth Relic": "Temple of the Tooth",
  "Horton Plains National Park": "Horton Plains National Park",
  "Galle Fort": "Galle Fort",
  "Mirissa Beach": "Mirissa",
  "Nine Arches Bridge": "Nine Arch Bridge",
  "Diyaluma Falls": "Diyaluma Falls",
  "Anuradhapura Sacred City": "Anuradhapura",
  "Polonnaruwa Ancient City": "Polonnaruwa",
  "Koneswaram Temple": "Koneswaram Temple",
  "Nilaveli Beach": "Nilaveli",
  "Jaffna Fort": "Jaffna Fort",
  "Kalpitiya Lagoon": "Kalpitiya",
  "Colombo National Museum": "National Museum of Colombo",
  "Adam's Peak": "Adam's Peak",
};

async function wikipediaBatchSummaries(destinations: Destination[]) {
  const titles = unique(
    destinations.map(
      (destination) =>
        wikipediaTitlesByDestination[destination.name] ?? destination.name,
    ),
  );
  if (!titles.length)
    return new Map<
      string,
      { summary?: string; image?: string; sourceUrl?: string }
    >();

  const params = new URLSearchParams({
    action: "query",
    prop: "pageimages|extracts",
    redirects: "1",
    titles: titles.join("|"),
    piprop: "thumbnail",
    pithumbsize: "900",
    exintro: "1",
    explaintext: "1",
    format: "json",
    origin: "*",
  });
  const data = await fetchJson<{
    query?: {
      redirects?: Array<{ from: string; to: string }>;
      pages?: Record<
        string,
        {
          title?: string;
          extract?: string;
          thumbnail?: { source?: string };
        }
      >;
    };
  }>(`https://en.wikipedia.org/w/api.php?${params.toString()}`, {
    headers: { "Api-User-Agent": "SerendibAITravel/1.0" },
  });
  const pages = Object.values(data.query?.pages ?? {});
  const redirects = new Map(
    (data.query?.redirects ?? []).map((redirect) => [
      normalizeTitle(redirect.from),
      normalizeTitle(redirect.to),
    ]),
  );
  const pagesByTitle = new Map(
    pages
      .filter((page) => page.title)
      .map((page) => [normalizeTitle(page.title ?? ""), page]),
  );
  const results = new Map<
    string,
    { summary?: string; image?: string; sourceUrl?: string }
  >();
  for (const destination of destinations) {
    const requestedTitle =
      wikipediaTitlesByDestination[destination.name] ?? destination.name;
    const targetTitle =
      redirects.get(normalizeTitle(requestedTitle)) ??
      normalizeTitle(requestedTitle);
    const page = pagesByTitle.get(targetTitle);
    if (!page?.title) continue;
    results.set(destination.id, {
      summary: page.extract,
      image: page.thumbnail?.source,
      sourceUrl: wikipediaPageUrl(page.title),
    });
  }
  return results;
}

async function wikimediaImage(query: string) {
  const params = new URLSearchParams({
    action: "query",
    generator: "search",
    gsrsearch: `${query} Sri Lanka`,
    gsrnamespace: "6",
    gsrlimit: "1",
    prop: "imageinfo",
    iiprop: "url",
    iiurlwidth: "800",
    format: "json",
    origin: "*",
  });
  const data = await fetchJson<{
    query?: {
      pages?: Record<
        string,
        { imageinfo?: Array<{ thumburl?: string; url?: string }> }
      >;
    };
  }>(`https://commons.wikimedia.org/w/api.php?${params.toString()}`, {
    headers: { "Api-User-Agent": "SerendibAITravel/1.0" },
  });
  const page = Object.values(data.query?.pages ?? {})[0];
  return page?.imageinfo?.[0]?.thumburl ?? page?.imageinfo?.[0]?.url;
}

async function pexelsImage(query: string) {
  const apiKey = serverEnv("PEXELS_API_KEY");
  if (!apiKey) return undefined;
  const params = new URLSearchParams({
    query: `${query} Sri Lanka`,
    per_page: "1",
    orientation: "landscape",
  });
  const data = await fetchJson<{
    photos?: Array<{ src?: { large?: string; medium?: string } }>;
  }>(`https://api.pexels.com/v1/search?${params.toString()}`, {
    headers: { Authorization: apiKey },
  });
  return data.photos?.[0]?.src?.large ?? data.photos?.[0]?.src?.medium;
}

async function enrichImageAndSummary(name: string) {
  const wiki = await safe(
    () => wikipediaSummary(name),
    { image: undefined, summary: undefined, sourceUrl: undefined },
  );
  const image =
    wiki.image ??
    (await safe(() => wikimediaImage(name), undefined)) ??
    (await safe(() => pexelsImage(name), undefined));
  return { ...wiki, image };
}

function featurePoint(feature: GeoFeature) {
  const properties = feature.properties ?? {};
  const coords = feature.geometry?.coordinates;
  return {
    lat: asNumber(properties.lat) ?? coords?.[1] ?? sriLankaCenter.lat,
    lng: asNumber(properties.lon) ?? coords?.[0] ?? sriLankaCenter.lng,
  };
}

function featureId(prefix: string, feature: GeoFeature) {
  const properties = feature.properties ?? {};
  const coords = feature.geometry?.coordinates;
  const providerId =
    asString(properties.place_id) ??
    asString(properties.osm_id) ??
    asString(properties.datasource?.toString()) ??
    asString(properties.name) ??
    `${prefix}-${coords?.[1] ?? sriLankaCenter.lat}-${coords?.[0] ?? sriLankaCenter.lng}`;
  return `${prefix}-${slugify(providerId)}`;
}

function placeName(properties: Record<string, unknown>) {
  return (
    asString(properties.name) ??
    asString(properties.address_line1) ??
    asString(properties.formatted) ??
    "Unnamed place"
  );
}

function placeRegion(properties: Record<string, unknown>) {
  return (
    asString(properties.city) ??
    asString(properties.county) ??
    asString(properties.state) ??
    asString(properties.address_line2) ??
    "Sri Lanka"
  );
}

function destinationCategory(categories: string[]): TourismCategory {
  const joined = categories.join(" ");
  if (/heritage|historic|monument|archaeological|castle|temple/.test(joined))
    return "Heritage";
  if (/beach|coast/.test(joined)) return "Beach";
  if (/national_park|zoo|wildlife/.test(joined)) return "Wildlife";
  if (/mountain|viewpoint|natural/.test(joined)) return "Nature";
  return "Cultural";
}

function escapeSvgText(value: string) {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function destinationFallbackImage(destination: {
  name: string;
  province: string;
  category: TourismCategory;
}) {
  const palettes: Record<TourismCategory, [string, string, string]> = {
    Heritage: ["#f8efe2", "#c17a36", "#7c3f1d"],
    Cultural: ["#eef6ff", "#0ea5e9", "#075985"],
    Wildlife: ["#edf7ed", "#65a30d", "#365314"],
    Beach: ["#e0f7ff", "#0284c7", "#0f766e"],
    "Hill Country": ["#effaf1", "#16a34a", "#166534"],
    Nature: ["#eefbf5", "#059669", "#064e3b"],
    Adventure: ["#fff7ed", "#ea580c", "#7c2d12"],
  };
  const [background, primary, text] = palettes[destination.category];
  const name = escapeSvgText(destination.name);
  const province = escapeSvgText(destination.province);
  const category = escapeSvgText(destination.category);
  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 900" role="img" aria-label="${name}">
      <defs>
        <linearGradient id="sky" x1="0" x2="1" y1="0" y2="1">
          <stop offset="0" stop-color="${background}"/>
          <stop offset="1" stop-color="#ffffff"/>
        </linearGradient>
      </defs>
      <rect width="1200" height="900" fill="url(#sky)"/>
      <circle cx="980" cy="170" r="92" fill="${primary}" opacity="0.24"/>
      <path d="M0 620 C180 520 260 560 420 470 C600 370 770 510 930 420 C1040 360 1120 390 1200 340 L1200 900 L0 900 Z" fill="${primary}" opacity="0.22"/>
      <path d="M0 710 C190 640 340 710 520 610 C710 505 860 630 1010 555 C1100 510 1160 520 1200 500 L1200 900 L0 900 Z" fill="${primary}" opacity="0.38"/>
      <path d="M0 775 C210 735 360 780 560 710 C780 635 960 735 1200 660 L1200 900 L0 900 Z" fill="${primary}" opacity="0.62"/>
      <rect x="72" y="72" rx="28" width="228" height="64" fill="#ffffff" opacity="0.86"/>
      <text x="96" y="114" font-family="Inter, Arial, sans-serif" font-size="30" font-weight="700" fill="${primary}">${category}</text>
      <text x="72" y="760" font-family="Inter, Arial, sans-serif" font-size="56" font-weight="800" fill="${text}">${name}</text>
      <text x="72" y="820" font-family="Inter, Arial, sans-serif" font-size="30" font-weight="600" fill="${text}" opacity="0.72">${province}</text>
    </svg>
  `;
  return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
}

function provinceFromPoint({ lat, lng }: { lat: number; lng: number }) {
  if (lat >= 9.1) return "Northern Province";
  if (lng >= 81.1 && lat >= 7.0) return "Eastern Province";
  if (lat >= 8.0 && lng >= 80.0 && lng < 81.2) return "North Central Province";
  if (lat >= 7.3 && lng < 80.2) return "North Western Province";
  if (lat >= 6.6 && lng < 80.3) return "Western Province";
  if (lat >= 6.7 && lng >= 80.3 && lng < 81.1) return "Central Province";
  if (lat >= 6.0 && lng >= 80.2 && lng < 81.0) return "Sabaragamuwa Province";
  if (lat >= 6.0 && lng >= 81.0) return "Uva Province";
  return "Southern Province";
}

function curatedDestination(
  input: Omit<
    Destination,
    | "id"
    | "slug"
    | "image"
    | "gallery"
    | "culturalGuidance"
    | "riskInfo"
    | "nearbyDestinationIds"
    | "nearbyRestaurantIds"
    | "nearbyHotelIds"
  > & { image?: string },
): Destination {
  const id = `dest-curated-${slugify(input.name)}`;
  const destination: Destination = {
    ...input,
    id,
    slug: slugify(`${input.name}-${id}`),
    image: undefined,
    gallery: [],
    culturalGuidance: [],
    riskInfo: [],
    nearbyDestinationIds: [],
    nearbyRestaurantIds: [],
    nearbyHotelIds: [],
  };
  const image = input.image ?? destinationFallbackImage(destination);
  return { ...destination, image, gallery: [image] };
}

const curatedDestinations: Destination[] = [
  curatedDestination({
    name: "Temple of the Sacred Tooth Relic",
    province: "Central Province",
    region: "Kandy",
    category: "Heritage",
    activities: ["history", "temples", "culture"],
    budgetLevel: "mid",
    season: ["Year-round", "Dec-Mar"],
    bestTimeToVisit: "Year-round",
    suggestedDuration: "2-3 hours",
    openingHours: "Daily",
    rating: 4.8,
    summary:
      "A landmark Buddhist temple complex beside Kandy Lake and one of Sri Lanka's most important cultural sites.",
    description:
      "A central Kandy heritage stop with museum spaces, ritual halls, and easy access to the lakefront.",
    location: { lat: 7.2936, lng: 80.6413 },
  }),
  curatedDestination({
    name: "Horton Plains National Park",
    province: "Central Province",
    region: "Nuwara Eliya District",
    category: "Nature",
    activities: ["hiking", "wildlife", "viewpoint"],
    budgetLevel: "mid",
    season: ["Jan-Apr", "Jul-Sep"],
    bestTimeToVisit: "January to April",
    suggestedDuration: "Half day",
    openingHours: "Early morning access recommended",
    rating: 4.7,
    summary:
      "Highland grasslands, cloud forest trails, and the popular World's End viewpoint loop.",
    description:
      "A cool-climate walking destination with open plains, forest sections, waterfalls, and wildlife sightings.",
    location: { lat: 6.8021, lng: 80.8091 },
  }),
  curatedDestination({
    name: "Galle Fort",
    province: "Southern Province",
    region: "Galle",
    category: "Heritage",
    activities: ["history", "food", "walking"],
    budgetLevel: "mid",
    season: ["Dec-Mar", "Year-round"],
    bestTimeToVisit: "December to March",
    suggestedDuration: "Half day",
    openingHours: "Open access",
    rating: 4.7,
    summary:
      "A fortified coastal old town with colonial streets, sea walls, cafes, museums, and sunset viewpoints.",
    description:
      "A walkable UNESCO-listed fort area where heritage buildings, small shops, and ocean views sit close together.",
    location: { lat: 6.0269, lng: 80.217 },
  }),
  curatedDestination({
    name: "Mirissa Beach",
    province: "Southern Province",
    region: "Matara District",
    category: "Beach",
    activities: ["beach", "surfing", "whale-watching"],
    budgetLevel: "mid",
    season: ["Nov-Apr"],
    bestTimeToVisit: "November to April",
    suggestedDuration: "1 day",
    openingHours: "Open access",
    rating: 4.6,
    summary:
      "A south coast beach base known for swimming, surfing, coconut hill views, and whale-watching departures.",
    description:
      "A relaxed beach stop with easy access to cafes, surf spots, and nearby coastal viewpoints.",
    location: { lat: 5.9483, lng: 80.4716 },
  }),
  curatedDestination({
    name: "Nine Arches Bridge",
    province: "Uva Province",
    region: "Ella",
    category: "Hill Country",
    activities: ["rail", "hiking", "photography"],
    budgetLevel: "low",
    season: ["Jan-Apr", "Year-round"],
    bestTimeToVisit: "January to April",
    suggestedDuration: "1-2 hours",
    openingHours: "Open access",
    rating: 4.6,
    summary:
      "A scenic colonial-era railway bridge surrounded by tea fields and forested hills near Ella.",
    description:
      "A popular Ella viewpoint reached by short walking paths from town or nearby trailheads.",
    location: { lat: 6.8768, lng: 81.0608 },
  }),
  curatedDestination({
    name: "Diyaluma Falls",
    province: "Uva Province",
    region: "Badulla District",
    category: "Nature",
    activities: ["hiking", "waterfall", "viewpoint"],
    budgetLevel: "low",
    season: ["Dec-Mar", "Jun-Aug"],
    bestTimeToVisit: "December to March",
    suggestedDuration: "Half day",
    openingHours: "Daylight hours",
    rating: 4.7,
    summary:
      "One of Sri Lanka's tallest waterfalls, with viewpoints and upper cascade pools reached by guided walks.",
    description:
      "A dramatic waterfall stop often paired with Ella or Haputale itineraries.",
    location: { lat: 6.7334, lng: 81.031 },
  }),
  curatedDestination({
    name: "Anuradhapura Sacred City",
    province: "North Central Province",
    region: "Anuradhapura",
    category: "Heritage",
    activities: ["history", "temples", "cycling"],
    budgetLevel: "mid",
    season: ["Year-round", "Dec-Mar"],
    bestTimeToVisit: "December to March",
    suggestedDuration: "1 day",
    openingHours: "Daily",
    rating: 4.8,
    summary:
      "Ancient stupas, monasteries, reservoirs, and pilgrimage sites spread across Sri Lanka's first capital.",
    description:
      "A large heritage zone best explored by tuk-tuk, bicycle, or guided route planning.",
    location: { lat: 8.3114, lng: 80.4037 },
  }),
  curatedDestination({
    name: "Polonnaruwa Ancient City",
    province: "North Central Province",
    region: "Polonnaruwa",
    category: "Heritage",
    activities: ["history", "cycling", "temples"],
    budgetLevel: "mid",
    season: ["Year-round", "Dec-Mar"],
    bestTimeToVisit: "December to March",
    suggestedDuration: "Half day",
    openingHours: "Daily",
    rating: 4.7,
    summary:
      "A compact ancient capital with palace ruins, carved Buddha statues, reservoirs, and cycle-friendly routes.",
    description:
      "A major Cultural Triangle site with several headline monuments close enough for a focused day visit.",
    location: { lat: 7.9403, lng: 81.0188 },
  }),
  curatedDestination({
    name: "Koneswaram Temple",
    province: "Eastern Province",
    region: "Trincomalee",
    category: "Cultural",
    activities: ["temples", "history", "viewpoint"],
    budgetLevel: "low",
    season: ["Feb-Jul"],
    bestTimeToVisit: "February to July",
    suggestedDuration: "1-2 hours",
    openingHours: "Daily",
    rating: 4.7,
    summary:
      "A cliff-top Hindu temple above Trincomalee's coastline, close to Fort Frederick and ocean viewpoints.",
    description:
      "A culturally important east coast stop with strong views over Back Bay and the harbour.",
    location: { lat: 8.5816, lng: 81.2452 },
  }),
  curatedDestination({
    name: "Nilaveli Beach",
    province: "Eastern Province",
    region: "Trincomalee District",
    category: "Beach",
    activities: ["beach", "snorkeling", "diving"],
    budgetLevel: "mid",
    season: ["Feb-Jul"],
    bestTimeToVisit: "February to July",
    suggestedDuration: "1 day",
    openingHours: "Open access",
    rating: 4.6,
    summary:
      "A wide east coast beach with calm-season swimming and boat access toward Pigeon Island.",
    description:
      "A Trincomalee-area coast destination suited to beach time, snorkeling plans, and relaxed stays.",
    location: { lat: 8.6833, lng: 81.1917 },
  }),
  curatedDestination({
    name: "Jaffna Fort",
    province: "Northern Province",
    region: "Jaffna",
    category: "Heritage",
    activities: ["history", "walking", "viewpoint"],
    budgetLevel: "low",
    season: ["Jan-Apr", "Jun-Aug"],
    bestTimeToVisit: "January to April",
    suggestedDuration: "1-2 hours",
    openingHours: "Daily",
    rating: 4.3,
    summary:
      "A large northern coastal fort with ramparts, open grounds, and views toward Jaffna Lagoon.",
    description:
      "A central Jaffna landmark that pairs well with the library, market streets, and Nallur temple.",
    location: { lat: 9.6625, lng: 80.0086 },
  }),
  curatedDestination({
    name: "Kalpitiya Lagoon",
    province: "North Western Province",
    region: "Puttalam District",
    category: "Beach",
    activities: ["beach", "kitesurfing", "dolphins"],
    budgetLevel: "mid",
    season: ["Nov-Apr", "Jun-Aug"],
    bestTimeToVisit: "November to April",
    suggestedDuration: "1 day",
    openingHours: "Open access",
    rating: 4.5,
    summary:
      "A lagoon and peninsula area known for kitesurfing seasons, dolphin trips, and quiet coastal stays.",
    description:
      "A wind and water-sports destination with beaches, lagoon launches, and boat excursions.",
    location: { lat: 8.2295, lng: 79.7593 },
  }),
  curatedDestination({
    name: "Colombo National Museum",
    province: "Western Province",
    region: "Colombo",
    category: "Cultural",
    activities: ["history", "museums", "city"],
    budgetLevel: "mid",
    season: ["Year-round"],
    bestTimeToVisit: "Year-round",
    suggestedDuration: "2-3 hours",
    openingHours: "Daily except public closures",
    rating: 4.5,
    summary:
      "Sri Lanka's main national museum, with galleries covering archaeology, art, royal regalia, and natural history.",
    description:
      "A practical city stop for understanding Sri Lankan history before or after longer regional travel.",
    location: { lat: 6.9107, lng: 79.8612 },
  }),
  curatedDestination({
    name: "Adam's Peak",
    province: "Sabaragamuwa Province",
    region: "Ratnapura District",
    category: "Adventure",
    activities: ["hiking", "pilgrimage", "viewpoint"],
    budgetLevel: "low",
    season: ["Dec-Mar"],
    bestTimeToVisit: "December to March",
    suggestedDuration: "Overnight hike",
    openingHours: "Seasonal pilgrimage route",
    rating: 4.8,
    summary:
      "A sacred summit climb known for sunrise views and a long stair route used during pilgrimage season.",
    description:
      "A challenging but popular overnight ascent from the Nallathanniya side during the main season.",
    location: { lat: 6.8096, lng: 80.4994 },
  }),
];

function mergeDestinations(
  preferred: Destination[],
  supplemental: Destination[],
) {
  const seen = new Set<string>();
  const merged: Destination[] = [];
  for (const destination of [...preferred, ...supplemental]) {
    const key = slugify(destination.name);
    if (seen.has(key)) continue;
    seen.add(key);
    merged.push(destination);
  }
  return merged;
}

function normalizeGeoDestination(feature: GeoFeature): Destination {
  const properties = feature.properties ?? {};
  const name = placeName(properties);
  const categories = Array.isArray(properties.categories)
    ? properties.categories.filter(
        (item): item is string => typeof item === "string",
      )
    : [];
  const location = featurePoint(feature);
  const id = featureId("dest", feature);
  const province =
    asString(properties.state) ?? provinceFromPoint(location) ?? "Sri Lanka";
  const category = destinationCategory(categories);
  const meta: ProviderMeta = {
    provider: "geoapify",
    providerId: id,
    sourceUrl: asString(properties.website),
  };

  return {
    id,
    slug: slugify(`${name}-${id}`),
    name,
    province,
    region: placeRegion(properties),
    category,
    activities: unique(
      categories
        .map((category) => category.split(".").at(-1) ?? category)
        .slice(0, 4),
    ),
    suggestedDuration: undefined,
    openingHours: asString(properties.opening_hours),
    entranceFee: undefined,
    rating: undefined,
    image: destinationFallbackImage({ name, province, category }),
    gallery: [],
    summary: asString(properties.formatted),
    description: undefined,
    culturalGuidance: [],
    riskInfo: [],
    weather: undefined,
    location,
    nearbyDestinationIds: [],
    nearbyRestaurantIds: [],
    nearbyHotelIds: [],
    source: meta,
  };
}

function normalizeOverpassDestination(element: OverpassElement): Destination {
  const tags = element.tags ?? {};
  const name = tags.name ?? "Unnamed place";
  const id = `dest-osm-${element.id}`;
  const location = {
    lat: element.lat ?? element.center?.lat ?? sriLankaCenter.lat,
    lng: element.lon ?? element.center?.lon ?? sriLankaCenter.lng,
  };
  const province = tags["addr:province"] ?? provinceFromPoint(location);
  const category = destinationCategory(Object.values(tags));
  return {
    id,
    slug: slugify(`${name}-${id}`),
    name,
    province,
    region: tags["addr:city"] ?? tags["addr:district"] ?? "Sri Lanka",
    category,
    activities: unique(
      [tags.tourism, tags.historic, tags.natural].filter(Boolean) as string[],
    ),
    suggestedDuration: undefined,
    openingHours: tags.opening_hours,
    entranceFee: undefined,
    rating: undefined,
    image: destinationFallbackImage({ name, province, category }),
    gallery: [],
    summary: tags.description ?? tags.wikipedia,
    description: undefined,
    culturalGuidance: [],
    riskInfo: [],
    weather: undefined,
    location,
    nearbyDestinationIds: [],
    nearbyRestaurantIds: [],
    nearbyHotelIds: [],
    source: { provider: "overpass", providerId: String(element.id) },
  };
}

function normalizeGeoRestaurant(feature: GeoFeature): Restaurant {
  const properties = feature.properties ?? {};
  const name = placeName(properties);
  const categories = Array.isArray(properties.categories)
    ? properties.categories.filter(
        (item): item is string => typeof item === "string",
      )
    : [];
  const id = featureId("rest", feature);
  return {
    id,
    name,
    destinationId: undefined,
    location: placeRegion(properties),
    cuisine: unique(
      categories
        .map((category) => category.split(".").at(-1) ?? category)
        .slice(0, 4),
    ),
    dietary: [],
    priceRange: undefined,
    isOpenNow: undefined,
    openingHours: asString(properties.opening_hours),
    rating: undefined,
    image: undefined,
    summary: asString(properties.formatted),
    source: {
      provider: "geoapify",
      providerId: id,
      sourceUrl: asString(properties.website),
    },
  };
}

function normalizeGeoHotel(feature: GeoFeature): Hotel {
  const properties = feature.properties ?? {};
  const name = placeName(properties);
  const categories = Array.isArray(properties.categories)
    ? properties.categories.filter(
        (item): item is string => typeof item === "string",
      )
    : [];
  const id = featureId("hotel", feature);
  return {
    id,
    name,
    destinationId: undefined,
    location: placeRegion(properties),
    level: undefined,
    facilities: unique(
      categories
        .map((category) => category.split(".").at(-1) ?? category)
        .slice(0, 4),
    ),
    pricePerNight: undefined,
    rating: undefined,
    image: undefined,
    summary: asString(properties.formatted),
    source: {
      provider: "geoapify",
      providerId: id,
      sourceUrl: asString(properties.website),
    },
  };
}

function normalizeGeoExperience(feature: GeoFeature): Experience {
  const destination = normalizeGeoDestination(feature);
  return {
    id: destination.id.replace(/^dest-/, "exp-"),
    title: destination.name,
    destinationId: destination.id,
    category:
      destination.category === "Wildlife"
        ? "Wildlife"
        : destination.category === "Beach"
          ? "Coast"
          : destination.category === "Adventure"
            ? "Adventure"
            : "Culture",
    duration: undefined,
    difficulty: undefined,
    weatherDependency: undefined,
    price: undefined,
    rating: undefined,
    image: destination.image,
    description: destination.summary,
    includes: [],
    avoidWhen: [],
    source: destination.source,
  };
}

function eventCategory(value?: string): Event["category"] {
  if (/food/i.test(value ?? "")) return "Food";
  if (/sport/i.test(value ?? "")) return "Sport";
  if (/festival|music|arts|culture/i.test(value ?? "")) return "Culture";
  if (/nature|outdoor|environment/i.test(value ?? "")) return "Nature";
  return "Festival";
}

function eventFallbackImage(event: {
  title: string;
  location: string;
  category: Event["category"];
}) {
  const palettes: Record<Event["category"], [string, string, string]> = {
    Festival: ["#fff7ed", "#f97316", "#7c2d12"],
    Culture: ["#eef6ff", "#0ea5e9", "#075985"],
    Food: ["#fef2f2", "#dc2626", "#7f1d1d"],
    Sport: ["#f0fdf4", "#16a34a", "#14532d"],
    Nature: ["#ecfdf5", "#059669", "#064e3b"],
  };
  const [background, primary, text] = palettes[event.category];
  const title = escapeSvgText(event.title);
  const location = escapeSvgText(event.location);
  const category = escapeSvgText(event.category);
  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 900" role="img" aria-label="${title}">
      <rect width="900" height="900" fill="${background}"/>
      <circle cx="720" cy="160" r="92" fill="${primary}" opacity="0.2"/>
      <circle cx="150" cy="760" r="130" fill="${primary}" opacity="0.16"/>
      <path d="M0 600 C150 520 300 610 460 500 C610 400 750 460 900 360 L900 900 L0 900 Z" fill="${primary}" opacity="0.24"/>
      <path d="M0 710 C180 640 360 730 540 640 C700 560 780 620 900 560 L900 900 L0 900 Z" fill="${primary}" opacity="0.52"/>
      <rect x="56" y="56" rx="24" width="214" height="58" fill="#ffffff" opacity="0.88"/>
      <text x="78" y="94" font-family="Inter, Arial, sans-serif" font-size="28" font-weight="800" fill="${primary}">${category}</text>
      <text x="56" y="690" font-family="Inter, Arial, sans-serif" font-size="48" font-weight="850" fill="${text}">${title}</text>
      <text x="56" y="748" font-family="Inter, Arial, sans-serif" font-size="28" font-weight="650" fill="${text}" opacity="0.72">${location}</text>
    </svg>
  `;
  return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
}

function localEvent(input: Omit<Event, "image" | "source">): Event {
  const event = {
    ...input,
    image: undefined,
    source: {
      provider: "local" as const,
      providerId: input.id,
      sourceUrl: "https://www.srilanka.travel/",
    },
  };
  return { ...event, image: eventFallbackImage(event) };
}

const verifiedLocalEvents: Event[] = [
  localEvent({
    id: "event-local-kataragama-esala-2026",
    title: "Kataragama Esala Festival",
    location: "Kataragama",
    category: "Festival",
    startsAt: "2026-07-01",
    endsAt: "2026-07-30",
    crowdLevel: "High",
    travelImpact: "Medium",
    summary:
      "Annual multi-faith pilgrimage and procession season centered on the Ruhunu Maha Kataragama Devalaya.",
  }),
  localEvent({
    id: "event-local-kandy-esala-perahera-2026",
    title: "Kandy Esala Perahera",
    location: "Kandy",
    category: "Festival",
    startsAt: "2026-08-01",
    endsAt: "2026-08-31",
    crowdLevel: "High",
    travelImpact: "High",
    summary:
      "Sri Lanka's landmark cultural procession season honouring the Sacred Tooth Relic in Kandy.",
  }),
  localEvent({
    id: "event-local-independence-day-2027",
    title: "Independence Day Events",
    location: "Colombo",
    category: "Culture",
    startsAt: "2027-02-04",
    crowdLevel: "Medium",
    travelImpact: "Medium",
    summary:
      "National ceremonies, flag displays, cultural performances and city events marking Sri Lanka's Independence Day.",
  }),
  localEvent({
    id: "event-local-galle-literary-festival-2027",
    title: "Galle Literary Festival",
    location: "Galle",
    category: "Culture",
    startsAt: "2027-02-05",
    endsAt: "2027-02-08",
    crowdLevel: "Medium",
    travelImpact: "Low",
    summary:
      "Annual literary and arts festival hosted around Galle Fort with talks, workshops and cultural programming.",
  }),
  localEvent({
    id: "event-local-sinhala-tamil-new-year-2027",
    title: "Sinhala and Tamil New Year",
    location: "Islandwide",
    category: "Culture",
    startsAt: "2027-04-13",
    endsAt: "2027-04-14",
    crowdLevel: "High",
    travelImpact: "High",
    summary:
      "Islandwide family, food, ritual and games celebrations marking the traditional New Year.",
  }),
  localEvent({
    id: "event-local-vesak-2027",
    title: "Vesak Festival",
    location: "Colombo",
    category: "Festival",
    startsAt: "2027-05-21",
    endsAt: "2027-05-22",
    crowdLevel: "High",
    travelImpact: "Medium",
    summary:
      "Lanterns, pandals, temple visits and dansal food stalls mark Sri Lanka's major Buddhist festival.",
  }),
  localEvent({
    id: "event-local-poson-2027",
    title: "Poson Festival",
    location: "Anuradhapura",
    category: "Festival",
    startsAt: "2027-06-19",
    endsAt: "2027-06-20",
    crowdLevel: "High",
    travelImpact: "Medium",
    summary:
      "Pilgrimage-focused Buddhist festival associated with Anuradhapura and Mihintale.",
  }),
];

function mergeEvents(primary: Event[], fallback: Event[]) {
  const seen = new Set<string>();
  return [...primary, ...fallback]
    .filter((event) => {
      const key = slugify(`${event.title}-${event.startsAt ?? ""}`);
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .sort((a, b) => (a.startsAt ?? "").localeCompare(b.startsAt ?? ""));
}

async function predictHqEvents() {
  const token = process.env.PREDICTHQ_API_TOKEN;
  if (!token) return [];
  const params = new URLSearchParams({
    country: "LK",
    "active.gte": new Date().toISOString().slice(0, 10),
    limit: "20",
    sort: "start",
  });
  const data = await fetchJson<{
    results?: Array<{
      id?: string;
      title?: string;
      description?: string;
      category?: string;
      start?: string;
      end?: string;
      rank?: number;
      entities?: Array<{ name?: string }>;
      geo?: { address?: { formatted_address?: string } };
    }>;
  }>(`https://api.predicthq.com/v1/events/?${params.toString()}`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
  });
  return (data.results ?? []).map((event): Event => {
    const location =
      event.geo?.address?.formatted_address ??
      event.entities?.map((entity) => entity.name).filter(Boolean).join(", ") ??
      "Sri Lanka";
    const category = eventCategory(event.category);
    const title = event.title ?? "Untitled Sri Lanka event";
    return {
      id: `event-predicthq-${slugify(event.id ?? title)}`,
      title,
      location,
      category,
      startsAt: event.start?.slice(0, 10),
      endsAt: event.end?.slice(0, 10),
      crowdLevel:
        event.rank != null && event.rank >= 70
          ? "High"
          : event.rank != null && event.rank >= 40
            ? "Medium"
            : "Low",
      travelImpact:
        event.rank != null && event.rank >= 70
          ? "High"
          : event.rank != null && event.rank >= 40
            ? "Medium"
            : "Low",
      image: eventFallbackImage({ title, location, category }),
      summary: event.description,
      source: {
        provider: "predicthq",
        providerId: event.id ?? title,
      },
    };
  });
}

async function ticketmasterEvents() {
  const apiKey = process.env.TICKETMASTER_API_KEY;
  if (!apiKey) return [];
  const params = new URLSearchParams({
    apikey: apiKey,
    countryCode: "LK",
    size: "20",
    sort: "date,asc",
  });
  const data = await fetchJson<{
    _embedded?: {
      events?: Array<{
        id?: string;
        name?: string;
        url?: string;
        info?: string;
        classifications?: Array<{ segment?: { name?: string } }>;
        dates?: {
          start?: { localDate?: string };
          end?: { localDate?: string };
        };
        images?: Array<{ url?: string; ratio?: string }>;
        _embedded?: {
          venues?: Array<{ name?: string; city?: { name?: string } }>;
        };
      }>;
    };
  }>(
    `https://app.ticketmaster.com/discovery/v2/events.json?${params.toString()}`,
  );
  return (data._embedded?.events ?? []).map((event): Event => {
    const venue = event._embedded?.venues?.[0];
    const location =
      [venue?.name, venue?.city?.name].filter(Boolean).join(", ") ||
      "Sri Lanka";
    const category = eventCategory(event.classifications?.[0]?.segment?.name);
    const title = event.name ?? "Untitled event";
    const image =
      event.images?.find((item) => item.ratio === "16_9")?.url ??
      event.images?.[0]?.url ??
      eventFallbackImage({ title, location, category });
    return {
      id: `event-ticketmaster-${slugify(event.id ?? title)}`,
      title,
      location,
      category,
      startsAt: event.dates?.start?.localDate,
      endsAt: event.dates?.end?.localDate,
      crowdLevel: undefined,
      travelImpact: undefined,
      image,
      summary: event.info,
      source: {
        provider: "ticketmaster",
        providerId: event.id ?? title,
        sourceUrl: event.url,
      },
    };
  });
}

async function enrichDestinations(
  destinations: Destination[],
  limit = enrichmentLimit,
) {
  const enriched = await mapWithConcurrency(
    destinations.slice(0, limit),
    enrichmentConcurrency,
    async (destination) => {
      const extra = await enrichImageAndSummary(destination.name);
      const source = destination.source
        ? {
            ...destination.source,
            sourceUrl: destination.source.sourceUrl ?? extra.sourceUrl,
          }
        : undefined;
      return {
        ...destination,
        image: extra.image ?? destination.image,
        gallery: extra.image ? [extra.image] : destination.gallery,
        summary: extra.summary ?? destination.summary,
        description: extra.summary ?? destination.description,
        source,
      };
    },
  );
  return [...enriched, ...destinations.slice(limit)];
}

async function enrichCuratedDestinations() {
  const summaries = await safe(
    () => wikipediaBatchSummaries(curatedDestinations),
    new Map<string, { summary?: string; image?: string; sourceUrl?: string }>(),
  );
  return curatedDestinations.map((destination) => {
    const extra = summaries.get(destination.id);
    const title =
      wikipediaTitlesByDestination[destination.name] ?? destination.name;
    return {
      ...destination,
      image: extra?.image ?? destination.image,
      gallery: extra?.image ? [extra.image] : destination.gallery,
      summary: extra?.summary ?? destination.summary,
      description: extra?.summary ?? destination.description,
      source: extra?.sourceUrl
        ? {
            provider: "wikipedia" as const,
            providerId: title,
            sourceUrl: extra.sourceUrl,
          }
        : destination.source,
    };
  });
}

async function enrichImages<
  T extends { name?: string; title?: string; image?: string },
>(items: T[]) {
  const enriched = await Promise.all(
    items.slice(0, enrichmentLimit).map(async (item) => ({
      ...item,
      image:
        item.image ??
        (await safe(
          () => pexelsImage(item.name ?? item.title ?? "Sri Lanka travel"),
          undefined,
        )),
    })),
  );
  return [...enriched, ...items.slice(enrichmentLimit)];
}

export const tourismApi = {
  getDestinations: async (filters: DestinationFilters = {}) =>
    filterDestinations(
      await tourismCache.getOrSet(
        "destinations:v4",
        cacheTtl.destinations,
        async () => {
          const curated = await enrichCuratedDestinations();
          const geo = await safe(
            () =>
              geoapifyPlaces(
                "tourism.sights,tourism.attraction,natural,heritage",
                40,
              ),
            [],
          );
          const normalized = geo
            .map(normalizeGeoDestination)
            .filter((item) => item.name !== "Unnamed place");
          if (normalized.length) {
            return mergeDestinations(
              curated,
              await enrichDestinations(normalized, destinationEnrichmentLimit),
            );
          }

          const overpass = await safe(
            () => overpassPlaces('"tourism"~"attraction|museum|viewpoint|zoo"'),
            [],
          );
          return mergeDestinations(
            curated,
            await enrichDestinations(
              overpass.map(normalizeOverpassDestination),
              destinationEnrichmentLimit,
            ),
          );
        },
      ),
      filters,
    ),

  getDestinationBySlug: async (slug: string) => {
    const destinations = await tourismApi.getDestinations();
    const found = destinations.find((destination) => destination.slug === slug);
    if (!found) return undefined;
    return tourismCache.getOrSet(
      `destination-detail:${slug}`,
      cacheTtl.details,
      async () => {
        const weather = await tourismApi.getWeather(
          found.location.lat,
          found.location.lng,
        );
        return { ...found, weather };
      },
    );
  },

  getExperiences: async (filters: ExperienceFilters = {}) =>
    filterExperiences(
      await tourismCache.getOrSet(
        "experiences:v1",
        cacheTtl.destinations,
        async () => {
          const geo = await safe(
            () =>
              geoapifyPlaces(
                "tourism.sights,tourism.attraction,natural,entertainment",
                30,
              ),
            [],
          );
          return enrichImages(geo.map(normalizeGeoExperience));
        },
      ),
      filters,
    ),

  getExperience: async (id: string) => {
    const experiences = await tourismApi.getExperiences();
    return experiences.find((experience) => experience.id === id);
  },

  getRestaurants: async (filters: RestaurantFilters = {}) =>
    filterRestaurants(
      await tourismCache.getOrSet(
        "restaurants:v1",
        cacheTtl.restaurants,
        async () => {
          const geo = await safe(
            () => geoapifyPlaces("catering.restaurant,catering.cafe", 40),
            [],
          );
          return enrichImages(geo.map(normalizeGeoRestaurant));
        },
      ),
      filters,
    ),

  getHotels: async (filters: HotelFilters = {}) =>
    filterHotels(
      await tourismCache.getOrSet("hotels:v1", cacheTtl.hotels, async () => {
        const geo = await safe(
          () =>
            geoapifyPlaces("accommodation.hotel,accommodation.guest_house", 40),
          [],
        );
        return enrichImages(geo.map(normalizeGeoHotel));
      }),
      filters,
    ),

  getHotel: async (id: string) => {
    const hotels = await tourismApi.getHotels();
    return hotels.find((hotel) => hotel.id === id);
  },

  getEvents: async (filters: EventFilters = {}) =>
    filterEvents(
      await tourismCache.getOrSet("events:v2", cacheTtl.events, async () => {
        const [predictHq, ticketmaster] = await Promise.all([
          safe(() => predictHqEvents(), []),
          safe(() => ticketmasterEvents(), []),
        ]);
        return mergeEvents([...predictHq, ...ticketmaster], verifiedLocalEvents);
      }),
      filters,
    ),

  getWeather: async (lat: number, lng: number) =>
    tourismCache.getOrSet(
      `weather:${lat.toFixed(3)}:${lng.toFixed(3)}`,
      cacheTtl.weather,
      async () => {
        const params = new URLSearchParams({
          latitude: String(lat),
          longitude: String(lng),
          current: "temperature_2m,rain,precipitation,cloud_cover",
          timezone: "Asia/Colombo",
        });
        const data = await safe(
          () =>
            fetchJson<{
              current?: {
                temperature_2m?: number;
                rain?: number;
                precipitation?: number;
                cloud_cover?: number;
              };
            }>(`https://api.open-meteo.com/v1/forecast?${params.toString()}`),
          {},
        );
        if (!data.current) return undefined;
        return {
          condition: `${data.current.cloud_cover ?? 0}% cloud cover`,
          temperatureC: data.current.temperature_2m,
          rainChance: data.current.rain ?? data.current.precipitation,
        };
      },
    ),

  getDiscoveryItemDetails: async (
    itemType: "destination" | "restaurant" | "event" | "experience" | "hotel",
    itemId: string,
  ) => {
    if (itemType === "destination")
      return (await tourismApi.getDestinations()).find(
        (item) => item.id === itemId,
      );
    if (itemType === "restaurant")
      return (await tourismApi.getRestaurants()).find(
        (item) => item.id === itemId,
      );
    if (itemType === "event")
      return (await tourismApi.getEvents()).find((item) => item.id === itemId);
    if (itemType === "experience")
      return (await tourismApi.getExperiences()).find(
        (item) => item.id === itemId,
      );
    return (await tourismApi.getHotels()).find((item) => item.id === itemId);
  },
};
