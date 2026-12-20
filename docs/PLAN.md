# Plan

_Written on 17 Dec 2026, before the code moved into `backend/` and `frontend/`; the paths below are from then. The current layout is in the README._

Status: approved on 17 Dec 2026, with the changes listed in section 9.

## 1. Facts checked on 17 Dec 2026

| Item | Finding | Source |
|---|---|---|
| Django | 6.1.4 (2 Dec 2026), supports Python 3.12 to 3.15 | PyPI |
| Django REST framework | 3.18.3, supports Django 6.1 and Python 3.15 | PyPI |
| Python | 3.15 is the latest stable line (3.15.0 final on 9 Oct 2026, 3.15.3 now). The project supports 3.12 and newer. | discuss.python.org release post |
| numpy / scipy | 2.5.5 / 1.18.1, both ship Python 3.15 wheels | PyPI |
| Test and tooling | pytest 9.2.0, pytest-django 4.14.0, pytest-cov 7.1.0, ruff 0.17.7, mypy 2.5.0, django-stubs 6.1.3, djangorestframework-stubs 3.18.2, httpx 0.29.0, respx 0.23.1, drf-spectacular 0.30.0, gunicorn 27.0.1, whitenoise 6.12.0 | PyPI |

All versions are pinned with a lock file (uv). I re-check PyPI on the day of the final push.

### The CSV

- 8,151 rows, 6,738 unique OPIS IDs.
- 678 IDs appear more than once (1,413 extra rows). For every one of them the name, address, city, state and Rack ID are the same; only the price differs (597 IDs). 26 rows are exact copies. There is no date column, so there is no way to know which price is newest. Median spread between the lowest and highest price of one ID is $0.06, the largest is $0.90.
- 620 rows are in Canada (ON, AB, BC, MB, SK, YT, QC, NS, NB). They are dropped: the API is US only.
- After that: 7,531 US rows, 6,626 US stations, 3,808 distinct city + state pairs.
- 1,356 fields have stray spaces (mostly the City column, padded to 40 characters).
- Prices are between $2.687 and $6.399, all parse as numbers.
- 4,175 US rows have an address like "I-44, EXIT 283", which names an interstate and an exit number. The rest are mostly "US-69 & SR-21" style, with only 7 street addresses.
- California has only 16 rows, so a trip that starts deep in California relies on the starting fuel.

## 2. Outside services

The rule from the brief: free, as few calls as possible, respect each service's policy.

### Routing: Valhalla on the FOSSGIS public server, truck profile (recommended)

| Option | Key | Truck routing | Notes |
|---|---|---|---|
| Valhalla, FOSSGIS public server | No | Yes (`truck` costing: height, weight, hazmat) | One call returns full shape (encoded polyline, 6 digits), length and time. Fair use, about 1 request per second, valid User-Agent. |
| OSRM demo server (router.project-osrm.org) | No | No, car only | Very fast. Policy: at most 1 request per second, no heavy use, valid User-Agent. |
| OpenRouteService `driving-hgv` | Yes, free account | Yes | 6,000 km route limit (coast to coast is about 4,500 km). Needs a key, so the reviewer needs a sign-up to run it. |
| GraphHopper free | Yes | No on the free plan | Not chosen. |

Why Valhalla: it is the only option that is free, needs no key and routes for a truck. A truck route matters here because the vehicle has a 500 mile range and fills up at truck stops. No key means the reviewer runs it with zero setup and CI never needs a secret.

Router choice before the call (changed after review): the Valhalla public server rejects trips longer than about 930 miles in a straight line. So the router is picked before calling, from the straight-line distance between start and finish: Valhalla truck below the limit, OSRM (car) above it. That is always exactly 1 routing call. The response shows `provider` and `profile`, and the README explains why a long trip uses a car profile. The exact limit is confirmed with a live call in step 3 and kept in a setting.

Open check: the FOSSGIS terms page is behind a bot check, so I could not read the exact Valhalla terms myself. I will confirm them with a live call in step 3 before relying on them.

### Geocoding: local first, then Nominatim

1. Coordinates (`{"lat": .., "lon": ..}` or `"lat,lon"`) skip geocoding.
2. Input in the form "City, ST" is looked up in the same Census place list used for the stops. No outside call.
3. Anything else (a street address, a ZIP, a landmark) goes to Nominatim with `countrycodes=us`, `limit=1`.

So a normal request makes exactly 1 outside call (the route). The worst case is 3 (two geocodes plus the route).

Nominatim policy, which the code follows: https://operations.osmfoundation.org/policies/nominatim/
- at most 1 request per second for the whole app (a process-wide throttle),
- a User-Agent that names the app (set in `.env`),
- results cached,
- attribution shown ("Search by Nominatim, data (c) OpenStreetMap contributors, ODbL"),
- no autocomplete, no bulk use,
- it can be switched off by setting `GEOCODER=none`, with no code change, as the policy asks.

Why not the US Census geocoder for user input: it only matches street addresses, so "Chicago, IL" fails. It is still useful offline for stop data (see below).

### Map tiles

Leaflet with OpenStreetMap tiles, with the attribution the OSM tile policy requires. The map page makes no routing call; it draws the stored result.

## 3. Placing the stops on the map (offline, re-runnable)

Script: `python manage.py build_stops` (or `make data`). It downloads public files into `data/raw/` (not committed), and writes `data/stops.csv` (committed, about 1 MB). The app loads that file once at start-up. No geocoding happens during a request.

Sources, in order of precision:

1. `exit`: for "I-44, EXIT 283" addresses, the OpenStreetMap motorway exit node with `ref=283` on a road tagged `I 44`, nearest to the city and within a sanity distance of it. One bulk Overpass query per run (well within Overpass fair use). Accuracy: about 100 m.
2. `place`: City + State matched to the US Census Gazetteer places file (incorporated places and census-designated places), after cleaning names ("St." to "Saint", "Ft" to "Fort", "Mt" to "Mount", suffixes like "city", "town", "CDP"). Accuracy: the town's internal point. The Gazetteer also gives land area, so each stop gets an `uncertainty_miles` value from the town's size.
3. `cousub`: Census county subdivisions (townships in the Midwest and Northeast), same matching.
4. `gnis`: USGS GNIS populated places, for small unincorporated communities that the Census lists do not have.
5. `state`: state centre, as a last resort. These stops are kept in the data file but excluded from planning by default, because a state centre can be hundreds of miles from the real stop.

A note on "county centre": the CSV has no county, and a county cannot be found from a city name that did not match anything, so a county fallback is not possible from this data alone. GNIS covers that gap better, because it lists small communities directly.

Cleaning rules: trim spaces, upper/lower case fixed, drop non-US states, drop rows with bad or out-of-range prices, collapse duplicate IDs with the rule you choose (question 1).

Proof: the README reports counts per precision and unplaced rows, and `docs/DATA.md` has a hand-checked sample of 20 stops with a map link for each, so the reviewer can check them too.

## 4. Stops near the route

- Decode the route shape into a NumPy array, convert to 3D unit vectors (so distances are correct on the sphere, no projection trouble across a continent), and compute the cumulative mile of every vertex.
- Build a SciPy `cKDTree` on the route vertices (built per request, about 50k points coast to coast, a few ms). Query all stops (bounding-box filtered first) for their nearest vertex, then project each candidate onto the two neighbouring segments for the exact off-route distance and route mile.
- A stop is a candidate if `off_route_miles - uncertainty_miles <= max_offroute_miles` (default 2 miles).
- Target: under 30 ms for a 2,800 mile trip. Measured and reported.

## 5. Fuel plan: provably cheapest

Inputs: candidate stops sorted by route mile, tank range R = 500 miles, 10 mpg (so the tank holds 50 gallons), starting fuel, required fuel at the finish.

Default (detour miles not counted): the classic greedy for the gas station problem on a fixed route (Khuller, Malekian and Mestre, 2007). At each stop:
- if a cheaper stop is within range, buy just enough fuel to reach the nearest cheaper one;
- otherwise fill the tank and go on.

Why it is optimal (exchange argument): any gallon used between two points can be bought at the cheapest stop reachable before that point. Buying more than needed at a dearer stop when a cheaper one is reachable can be swapped for buying it at the cheaper one, which never costs more. Filling up when nothing cheaper is in range is right because every gallon used in the next 500 miles would otherwise be bought at a higher price. O(n log n) with a "next cheaper stop" stack.

Option `count_detour: true`: getting to a stop and back costs 2 x off-route miles. That adds a fixed cost per stop, which breaks the greedy. In that case I use the exact dynamic programme from the same paper, over the finite set of fuel levels an optimal plan can have at each stop. Slower (about n squared), so it is an option, not the default.

Proof of correctness: random tests (fixed seeds, 2 to 8 stops, thousands of cases) compare both algorithms with a brute-force solver that tries every stop set and solves the purchase amounts exactly. Plus hand-made edge cases.

Clear errors:
- trip under the range with enough starting fuel: no stops, cost $0, says so;
- a stretch longer than the range with no stops: 422 with the miles where the gap starts and ends and the nearest places;
- start or finish outside the USA: 422;
- same start and finish (under 0.1 mile apart): 422;
- place not found: 422 with the text that failed;
- outside service down or slow: 502 or 504 with which service failed.

## 6. API

`POST /api/v1/route-plans/`

```json
{
  "start": "Los Angeles, CA",
  "finish": {"lat": 40.7128, "lon": -74.0060},
  "options": {
    "start_fuel_fraction": 1.0,
    "end_fuel_fraction": 0.0,
    "max_offroute_miles": 2,
    "count_detour": false
  }
}
```

Response 200 (shortened):

```json
{
  "plan_id": "c1f3...",
  "map_url": "https://host/api/v1/route-plans/c1f3.../map/",
  "start":  {"query": "Los Angeles, CA", "label": "Los Angeles, CA", "lat": 34.05, "lon": -118.24, "source": "local"},
  "finish": {"query": {"lat": 40.7128, "lon": -74.006}, "label": "40.7128, -74.0060", "lat": 40.7128, "lon": -74.006, "source": "coordinates"},
  "route": {"distance_miles": 2789.4, "duration_hours": 41.2, "provider": "valhalla", "profile": "truck"},
  "fuel_stops": [
    {"sequence": 1, "opis_id": 7, "name": "WOODSHED OF BIG CABIN", "address": "I-44, EXIT 283 & US-69",
     "city": "Big Cabin", "state": "OK", "lat": 36.53, "lon": -95.22, "location_precision": "exit",
     "price_per_gallon": 3.007, "route_mile": 1412.6, "off_route_miles": 0.1,
     "gallons": 50.0, "cost_usd": 150.37}
  ],
  "totals": {"distance_miles": 2789.4, "gallons_used": 278.9, "gallons_purchased": 228.9, "fuel_cost_usd": 712.44, "stops": 5},
  "assumptions": {"tank_range_miles": 500, "mpg": 10, "start_fuel_fraction": 1.0, "end_fuel_fraction": 0.0, "max_offroute_miles": 2, "count_detour": false, "duplicate_price_rule": "median"},
  "geojson": {"type": "FeatureCollection", "features": ["route LineString (simplified)", "start, finish and stop Points"]},
  "meta": {"external_calls": {"geocoding": 0, "routing": 1, "total": 1},
           "cache": {"route": "miss"},
           "timings_ms": {"geocode": 0.2, "route": 850.0, "stops_lookup": 12.0, "fuel_plan": 1.5, "serialize": 4.0, "total": 870.0}}
}
```

Other endpoints:
- `GET /api/v1/route-plans/<plan_id>/map/`: Leaflet page with the route, numbered stops, prices in popups and a summary panel. Served from the cache, no new outside call.
- `GET /api/v1/route-plans/?start=Chicago, IL&finish=Dallas, TX` (same options as query parameters), so a reviewer can try it straight from a browser address bar.
- `GET /api/v1/health/`: stops loaded, data version.
- `GET /api/docs/`: OpenAPI docs (drf-spectacular), so the reviewer can try it in the browser.

The route line in the JSON is simplified (Douglas-Peucker, about 50 m tolerance) so the response stays small (target under 150 KB coast to coast). The full geometry is used for the stop lookup.

Caching: geocode results 30 days, routes 7 days, plans 1 day. Django file-based cache, so it works across gunicorn workers and survives restarts. Every outside call has a connect and read timeout.

## 7. Project layout

```
config/                 settings (from environment), urls, wsgi
routeplanner/
  api/                  serializers, views, urls, error handling
  services/
    geocoding.py        local + Nominatim, throttle, cache
    routing.py          Valhalla + OSRM adapters, one interface
    stops.py            loads data/stops.csv once, spatial index
    corridor.py         stops near the route, route mile, off-route distance
    fuel_plan.py        greedy + DP, pure functions, no Django
    planner.py          runs the steps, counts calls, times each stage
    geo.py              polyline decode, distances, simplification
  management/commands/build_stops.py
  templates/            map page
tests/                  unit, API, brute-force property tests
data/                   CSV from Spotter, stops.csv (built)
docs/                   PLAN.md, DECISIONS.md, DATA.md
postman/                collection with saved example trips
Dockerfile, docker-compose.yml, Makefile, pyproject.toml, uv.lock, .env.example
.github/workflows/ci.yml   ruff, mypy, pytest with coverage
```

One command each: `make setup`, `make run`, `make test` (and `docker compose up`). Without uv: `pip install -r requirements.txt` (exported from the lock file). CI runs on Python 3.12 and 3.15; Docker uses 3.15.

## 8. Risks

1. My build workspace cannot reach the outside services (Valhalla, OSRM, Nominatim, Census, USGS, Overpass are all blocked here). Unit tests are offline anyway, but the data build and live timings need the internet. Plan: a GitHub Actions job on a temporary branch runs the data downloads and the live trips, and pushes the results back to that branch; I fetch them and then delete the branch. Nothing from it reaches `main` except files I commit myself.
2. Free public servers can be slow or down on the day. Mitigation: timeouts, caching, a clear 502/504 error, and the Postman collection has saved example responses.
3. Valhalla truck routes for 2,800 miles may take a few seconds cold. Warm requests come from the cache. If the cold time is poor, I will report it honestly and compare with OSRM in step 3.
4. Exit matching depends on OSM tags. Unmatched rows fall back to town level, and the README reports how many.
5. Time: about 21.5 hours to the 18 Dec 18:00 Dhaka target. Rough budget: step 2 about 4 h, step 3 about 3 h, step 4 about 3 h, step 5 about 3 h, step 6 about 4 h, step 7 about 1.5 h. The step 4 stop waits for your OK, so a quick reply there keeps it on track.

## 9. Changes after review (17 Dec 2026)

- Router picked from the straight-line distance (Valhalla truck under the limit, OSRM car over it), always 1 routing call. No fallback second call.
- `requires-python >= 3.12`, CI on 3.12 and 3.15, Docker on 3.15.
- With a full starting tank the first 500 miles of fuel are not bought on the trip. The response shows `gallons_used` and `gallons_purchased` side by side, the README explains it, and the Postman collection has an example with an empty starting tank.
- `requirements.txt` exported from the lock file, so `pip install -r requirements.txt` works. Docker kept.
- Temporary Actions branch: nothing the Actions bot commits reaches `main`. Results are copied in with a normal commit, then the branch is deleted.
- Added `GET /api/v1/route-plans/?start=...&finish=...` for browser testing.
- Hosting decided in step 5 (Vercel free plan to be checked first), only with your yes.
