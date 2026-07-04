# Serendib Frontend

Vite + TanStack Start tourism frontend for Sri Lanka trip discovery, AI-assisted itinerary planning, local MVP persistence, trip workspaces and live-trip monitoring.

## Run

```bash
npm install
npm run dev
```

The repository includes `bun.lock` and `bunfig.toml`, so Bun can also be used when available:

```bash
bun install
bun run dev
```

## Checks

```bash
npx tsc --noEmit
npm run lint
npm test
npm run build
```

In restricted sandboxes, `npm test` may need permission to create the local `tsx` IPC pipe.

## External Discovery Data

Runtime discovery content is fetched through TanStack Start server functions and the server-only aggregation service in `src/server/tourism-api.server.ts`.

Server-only provider keys are documented in `.env.example`:

- `GEOAPIFY_API_KEY`
- `PEXELS_API_KEY`
- `TICKETMASTER_API_KEY`

Geoapify is used for places, Overpass is used as a fallback, Wikipedia/Wikimedia/Pexels enrich destination summaries and images, Ticketmaster supplies Sri Lanka events when available, and Open-Meteo supplies destination detail weather. Provider responses are normalized before reaching route components.

## Local MVP Persistence

Runtime-local persistence is stored as JSON at `.tanstack/tourism-store.json` and is accessed through `src/server/tourism-repository.server.ts`.

Persisted local data includes saved items, trips, reviews and itinerary activity status. `DEMO_USER_ID` is used until authentication is implemented.

## AI Contract

The planner UI calls TanStack Start server functions from `src/functions/tourism-functions.ts`.

Supported backend proxy contracts:

- `POST /api/ai/trip-plan`
- `POST /api/ai/risk-check`

`src/services/ai-adapter.ts` requires `AI_BACKEND_URL` and forwards planner requests to the real Python multi-agent API. Backend failures are shown to the user; no mock itinerary or risk result is substituted. Copy `.env.example` to `.env.local` before starting the frontend.

Start the Python API from the repository root:

```bash
tourist-companion-api
```

During development, this is equivalent to `python -m uvicorn tourist_companion_ai.api:app --reload --port 8000`.

The AI Planner displays the validated day-by-day result and the typed agent
handoff event timeline. Accepting the draft saves its itinerary into the trip
workspace instead of creating an empty trip.
