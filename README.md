# Fuel Route Planner

[![CI](https://github.com/abdullahaljubayer-101/fuel-route-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/abdullahaljubayer-101/fuel-route-planner/actions/workflows/ci.yml)

**Live app: https://fuel-route-plan.vercel.app** · [API docs](https://fuel-route-plan.vercel.app/api/docs/) · Video walkthrough: _(link coming)_

The earlier address, fuel-stop-planner.vercel.app, still works.

Plan a US truck trip and the cheapest fuel stops along it. Enter a start and a finish, and the app shows the route on a map, where to fill up, how much to buy at each stop and what the fuel costs. The truck goes 500 miles on a tank, at 10 miles a gallon.

Built for the Spotter Labs backend take-home (Django + Django REST framework), then given a React + TypeScript front end and hosted on Vercel as one project.

![Los Angeles to New York: six fuel stops and the fuel bill](docs/images/plan-la-ny.png)

![Planning a trip in the app: pick an example, then hover the stops](docs/images/demo.gif)

<p align="center"><img src="docs/images/phone-dallas-denver.png" alt="Dallas to Denver on a phone, with the bottom sheet at half height" width="280"> &nbsp; <img src="docs/images/plan-la-ny-dark.png" alt="Los Angeles to New York in dark mode" width="520"></p>

## What it does

- **One call to the outside world per trip.** The route is the only outside call. Fuel stops were placed on the map ahead of time, and "City, ST" places are looked up in a local Census table. Every response says how many outside calls it made and how long each step took.
- **The cheapest fuel, proven.** The fuel plan comes from an exact algorithm. In the tests, 320 random small trips are checked against a brute-force solver that tries every combination of stops, and 300 larger ones check the fast and the exact planner against each other.
- **Fast.** On the live site, a repeat request takes 6 to 107 ms of our own work. The first request for a new trip adds one routing call of 0.1 to 0.3 s. The app scores 98 to 99 for performance and 100 for accessibility and best practices in Lighthouse (desktop).
- **Clear when a trip is impossible.** A stretch with no fuel stop within one tank, a place outside the USA, or the same start and finish each get a plain error that says where and why.


## Try it

- In the app: click one of the three example trips, or type a start and a finish (`/` jumps to the form, Ctrl or Cmd + Enter plans). Hover a stop in the list to find it on the map, or a pin to find it in the list; click a stop to move the map to it. The address bar always holds a link to the current plan, and **Copy share link** copies it. Dark mode follows your system setting.
- From a terminal:

```bash
curl -s https://fuel-route-plan.vercel.app/api/v1/route-plans/ \
  -H 'Content-Type: application/json' \
  -d '{"start": "Los Angeles, CA", "finish": "New York, NY"}'
```

- In Postman: import [`postman/fuel-route-planner.postman_collection.json`](postman/fuel-route-planner.postman_collection.json). It has every example trip, including Los Angeles to New York at the default $10 stop cost and at $0, and a nearly empty tank, each with a saved live response and tests.

## How it works

```mermaid
flowchart LR
    A[Start and finish] --> B{Geocode}
    B -- "lat,lon" --> C
    B -- "City, ST: local Census table" --> C
    B -- "anything else: Nominatim, 1 call" --> C
    C[Route: 1 call<br/>Valhalla truck under 925 mi,<br/>OSRM over it] --> D[Stops near the route<br/>KD-tree over 6,600 placed stops]
    D --> E[Fuel plan<br/>exact algorithm]
    E --> F[JSON + GeoJSON + map link]
    G[(Fuel price CSV)] -. "offline, once: build_stops" .-> H[(backend/data/stops.csv<br/>every stop placed)]
    H --> D
```

1. **Placing the stops (offline, once).** The fuel price list has no coordinates. `make data` (Django's `build_stops` command) places all 6,626 US stations: 3,428 at their exact interstate exit (matched to OpenStreetMap), the rest at their town's Census centre, with an uncertainty in miles for each. Nothing is geocoded while a request runs. Details and a 50-stop check against OpenStreetMap: [docs/DATA.md](docs/DATA.md).
2. **Geocoding.** Coordinates are used as they are. "City, ST" is looked up in the local Census place table. Anything else (a street address, a landmark) goes to Nominatim, at most once a second, and is cached.
3. **Routing.** One call. Valhalla's public server routes trucks but refuses trips over about 930 miles in a straight line, so longer trips use OSRM (car profile). The response says which one was used.
4. **Stops near the route.** The route is resampled every half mile and put in a KD-tree on the sphere. Each stop gets its distance off the route and its mile along it. A stop counts if it is within 2 miles of the route, allowing for its location uncertainty.
5. **The fuel plan.** With no cost per stop, this is the classic gas station problem, and a greedy rule is optimal: fill up when nothing cheaper is within reach, otherwise buy just enough to get to the next cheaper stop. With a cost per stop (the default, see below), the planner uses an exact dynamic programme over the fuel levels an optimal plan can have. Both are tested against a brute-force solver on small random cases.
6. **The map.** The response has the route as GeoJSON with the stops as points, and a `map_url`: a plain Leaflet page that draws the plan without another routing call.
7. **The app.** React + TypeScript (Vite) on a full-screen Leaflet map with OpenStreetMap tiles drawn in grey, a floating panel on desktop and a bottom sheet on phones. It calls the same public API (`GET /api/v1/route-plans/?start=...&finish=...`), so a share link is just the request in the address bar.

## API

Interactive docs: [/api/docs/](https://fuel-route-plan.vercel.app/api/docs/) (OpenAPI schema at `/api/schema/`).

### `POST /api/v1/route-plans/`

```json
{
  "start": "Dallas, TX",
  "finish": "Denver, CO",
  "options": {"start_fuel_fraction": 1, "stop_cost_usd": 10}
}
```

`start` and `finish` take "City, ST", an address, `"lat,lon"` or `{"lat": .., "lon": ..}`. All options are optional:

| Option | Default | Meaning |
| --- | --- | --- |
| `start_fuel_fraction` | `1` | Fuel at the start, as a share of a full tank. |
| `end_fuel_fraction` | `0` | Fuel that must be left at the finish. |
| `stop_cost_usd` | `10` | The time cost of one stop, in dollars. It only steers the choice of stops and is **not** added to the fuel bill. `0` gives the strictly cheapest fuel. |
| `max_offroute_miles` | `2` | How far from the route a stop may be. |
| `count_detour` | `false` | Count the miles to each stop and back. |

Response (Dallas to Denver, shortened):

```json
{
  "plan_id": "ec974027444d73ca",
  "map_url": "https://fuel-route-plan.vercel.app/api/v1/route-plans/map/?start=Dallas%2C+TX&finish=Denver%2C+CO",
  "start": {"query": "Dallas, TX", "label": "Dallas, TX", "lat": 32.79333, "lon": -96.76651, "source": "local"},
  "route": {"distance_miles": 882.2, "duration_hours": 13.16, "provider": "valhalla", "profile": "truck"},
  "fuel_stops": [
    {
      "sequence": 1, "opis_id": 72786, "name": "QUIKTRIP #333", "address": "I-135, EXIT 31",
      "city": "Newton", "state": "KS", "lat": 38.0461, "lon": -97.32281,
      "location_precision": "exit", "location_uncertainty_miles": 0.5,
      "price_per_gallon": 2.949, "route_mile": 395.5, "off_route_miles": 0.02,
      "gallons": 38.22, "cost_usd": 112.71
    }
  ],
  "totals": {"distance_miles": 882.2, "gallons_used": 88.22, "gallons_purchased": 38.22,
             "fuel_cost_usd": 112.71, "stops": 1, "candidate_stops": 90},
  "geojson": {"type": "FeatureCollection", "features": ["route line, start, finish, one point per stop"]},
  "meta": {
    "external_calls": {"total": 0},
    "cache": {"route": "hit"},
    "timings_ms": {"geocode_ms": 0.9, "route_ms": 0.2, "decode_ms": 1.4, "stops_near_route_ms": 7.57,
                   "fuel_plan_ms": 8.19, "response_ms": 0.61, "total_ms": 19.39},
    "our_side_ms": 19.39
  }
}
```

`gallons_used` is what the trip burns; `gallons_purchased` is what is bought on the way. With a full tank at the start, the first 50 gallons are already in the tank, so the fuel bill only counts what is bought.

### Other endpoints

| Endpoint | What it does |
| --- | --- |
| `GET /api/v1/route-plans/?start=...&finish=...` | The same plan from query parameters (the app's share links use this). |
| `GET /api/v1/route-plans/map/?start=...&finish=...` | The plain map page for a plan. |
| `GET /api/v1/places/?q=Dall` | Place search for the trip form, from the local Census table (no outside call). |
| `GET /api/v1/health/` | Stop data loaded, cache in use. |

### Errors

Every error has the same shape: `{"error": {"code", "message", "details"}}`.

| Status | Code | When |
| --- | --- | --- |
| 400 | `invalid_request` | A field is missing, out of range or unknown (a typo like `start_fuel` is an error, not silently ignored). |
| 422 | `location_not_found`, `outside_usa`, `same_place`, `no_route` | The places cannot make a US trip. |
| 422 | `no_fuel_plan` | No plan exists: a stretch longer than one tank with no stop (the details give the miles and a point near the gap), too little starting fuel, or too much fuel required at the finish. |
| 502 / 504 | `upstream_error` / `upstream_timeout` | The router or geocoder failed or was too slow. |

## Assumptions

- 500-mile range, 10 mpg, so a 50-gallon tank. Prices are the ones in the provided list, not live prices.
- The truck starts full and may arrive empty (both are options).
- A stop counts if it is within 2 miles of the route, allowing for how precisely it is placed. Detour miles are not counted unless asked.
- A **$10 time cost per stop** by default. The strictly cheapest plan for Los Angeles to New York makes 15 stops, some to buy a quarter of a gallon to save a cent. With $10 per stop it makes 6 stops for $8.71 more fuel. The time cost is never added to the fuel bill. `stop_cost_usd: 0` gives the strictly cheapest plan.
- Stations listed more than once with different prices use the median price (there is no date to pick the latest).
- Trips over about 925 miles in a straight line are routed for a car (OSRM), because the free truck router does not take them. The response says which profile was used.

## Data accuracy

From [docs/DATA.md](docs/DATA.md), built from the 8,151-row price list:

| Placed at | Stops | Typical error |
| --- | --- | --- |
| Interstate exit (OpenStreetMap) | 3,428 | about 0.5 mi |
| Census town centre | 3,045 | town size (median 1.5 mi) |
| Census county subdivision | 74 | median 3.3 mi |
| USGS community | 66 | about 2 mi |
| State centre (not used for planning) | 13 | - |
| Not placed | 0 | - |

620 Canadian rows were dropped. In a check of 50 random stops against OpenStreetMap, 23 of 24 exit-placed stops had a fuel station within 0.5 miles.

## Speed

Measured on the live site on 20 Dec 2026, from a GitHub Actions machine in the US to the Vercel function in Frankfurt. "Our side" is the time spent in our code, measured by the server; "wall" includes the network.

| Trip | First request (new route) | Repeat requests |
| --- | --- | --- |
| San Diego to Phoenix, 358 mi | 482 ms wall · 41 ms our side · 1 call | 197 to 208 ms wall · 8 to 9 ms our side · 0 calls |
| Chicago to Atlanta, 756 mi | 500 ms wall · 79 ms our side · 1 call | 196 to 232 ms wall · 31 ms our side · 0 calls |
| Seattle to Miami, 3,326 mi | 587 ms wall · 232 ms our side · 1 call | 278 to 371 ms wall · 105 to 107 ms our side · 0 calls |

The three example trips, repeated: Los Angeles to Las Vegas 6 ms, Dallas to Denver 20 ms, Los Angeles to New York 95 ms of our own work. The slowest step is the exact fuel plan on coast-to-coast trips (about 60 ms on the Vercel machine, about 20 ms in my build workspace); with `stop_cost_usd: 0` the greedy plan takes under 1 ms and the whole request about 33 ms. Times vary on Vercel's shared machines: in an earlier check, one repeat Seattle to Miami request took 190 ms of our own work.

The app itself, in Lighthouse (desktop preset, run on the live site from a CI machine, two runs): performance 98 to 99, accessibility 100, best practices 100, SEO 100, for both the start page and a plan.

## Run it locally

You need [uv](https://docs.astral.sh/uv/) (it fetches Python 3.12 or newer) and Node 22 or newer.

```bash
git clone https://github.com/abdullahaljubayer-101/fuel-route-planner.git
cd fuel-route-planner
make dev            # installs both sides, then the API on :8000 and the app on http://localhost:5173
```

With Docker instead: `docker compose up --build`, then open http://localhost:8080 (nginx serves the app and passes `/api/` to Django).

Checks, the same as CI: `make check` (ruff, mypy strict and pytest for the backend; oxlint, Prettier, TypeScript and Vitest for the frontend). `make help` lists every target.

## Tests and quality

- **Backend:** 881 pytest tests, 99% line coverage. Every outside service is mocked, so they run offline. They include the brute-force check of the fuel plan, API tests for each error, and tests on real saved router answers.
- **Frontend:** 33 Vitest + Testing Library tests, 99% line coverage: the trip form, its place search and keyboard shortcuts, share links, hover between the stop list and the map, the folded form, dark mode, the phone sheet, errors and Try again. Leaflet is replaced by a small test double, since jsdom has no layout.
- **CI** (GitHub Actions): lint, types and tests on Python 3.12, 3.14 and 3.15; the frontend checks and build; `docker compose up` must serve the app and the API through one address.
- **The live site** was checked end to end in a real browser (Chromium) after the last deploy, 84 checks: the API (plans, errors, call counts, map pages), all three examples on desktop and phone, hover both ways, share links, keyboard shortcuts, place search, errors and Try again, dark mode, reduced motion, the phone sheet, the old address, and an axe-core audit (WCAG 2.1 A and AA rules) of the start, plan, error and map screens in light and dark, on desktop and phone, with no violations.

## Project layout

```
backend/                Django project (manage.py, pyproject.toml, uv.lock, Dockerfile)
  config/               settings (all from environment variables), Vercel cache backend
  routeplanner/
    api/                serializers, views, error responses, response shaping
    services/
      geocoding.py      coordinates, local Census table, Nominatim
      routing.py        Valhalla and OSRM, one call, cached
      corridor.py       stops near the route (KD-tree)
      fuel_plan.py      greedy and exact plans, no Django
      planner.py        runs the steps, counts calls, times each stage
      place_search.py   type-ahead from the Census table
    stopdata/           the offline stop placement (build_stops)
    templates/, static/ the plain map page (Leaflet)
  data/                 the price list and the built stop and place files
  tests/                pytest
frontend/               React + TypeScript + Vite app (Dockerfile and nginx.conf for compose)
docs/                   DATA.md, DECISIONS.md (every decision and why), PLAN.md
postman/                Postman collection
vercel.json             one Vercel project: frontend/ at /, backend/ at /api
docker-compose.yml      both sides on http://localhost:8080
Makefile                make dev, make check, make test, make lint, make help
```

## Free services and their rules

- **Valhalla** (FOSSGIS public server) and **OSRM** (demo server): one routing call per new trip, at most one a second per server, a named User-Agent, results cached for 7 days.
- **Nominatim**: only for inputs the local table does not know, at most one a second, cached for 30 days, never used for type-ahead (its policy forbids it).
- **OpenStreetMap tiles** for the map, with attribution, drawn grey with a CSS filter. Every API response lists the attribution for the services it used.

## Limits and next steps

- Prices are a fixed file. A real product would load live prices on a schedule.
- Long trips use a car route. A paid or self-hosted truck router would remove the 930-mile limit.
- On Vercel, the one-a-second limits are kept per server copy, not across copies. Fine at this traffic; a shared rate limiter would be next.
- The shared cache is eventually consistent: in the first second after a new route is fetched, another server copy can miss it and fetch it again (one extra routing call, never a wrong answer).
- Town-placed stops (about half) are only as precise as their town. Matching station names to OpenStreetMap fuel stations would place more of them exactly.
- The exact fuel plan is O(n²) in the stops near the route; for very long routes a faster exact method would help.

Every design choice, the options weighed and why, is in [docs/DECISIONS.md](docs/DECISIONS.md).
