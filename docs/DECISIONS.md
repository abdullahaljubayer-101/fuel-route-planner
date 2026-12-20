# Decisions

Each entry: the decision, the options weighed, and why. Newest last.

## D1. Python 3.12 and newer, Django 6.1.4, DRF 3.18.3
- Options: support only the newest Python, or every version Django 6.1 supports.
- Chosen: `requires-python >= 3.12` (Django 6.1's own minimum), tested in CI on 3.12 and 3.15 (latest stable). Docker uses 3.15. Reviewers can run it on whatever recent Python they have.

## D2. Routing: Valhalla truck for shorter trips, OSRM for long ones, picked before the call
- Options: Valhalla public, OSRM demo, OpenRouteService driving-hgv, GraphHopper; and either fall back after a failed call or pick the router up front.
- Chosen: Valhalla (free, no key, truck routing) when the straight-line distance is under its public server limit (about 930 miles, confirmed live in step 3), OSRM (free, no key, car only) above it. Picking up front means exactly 1 routing call; a fallback would cost 2 calls on every long trip, because Valhalla would always reject it first. ORS also does trucks but needs a key and a sign-up.

## D3. Geocoding: coordinates, then local "City, ST" lookup, then Nominatim
- Options: Nominatim, US Census geocoder, Photon, ORS geocoding.
- Chosen: local lookup first (0 outside calls for most inputs), Nominatim for anything else. The Census geocoder needs a street address, so "Chicago, IL" fails. ORS needs a key.

## D4. Stop placement offline, best source first
- Order: OSM exit node, Census place, Census county subdivision, USGS GNIS populated place, state centre.
- A county fallback is not possible: the CSV has no county column.

## D5. Non-US rows dropped
- 620 Canadian rows. The API only plans US trips.

## D6. Fuel algorithm: greedy by default, exact DP when detours count
- The greedy is optimal when the fuel used between two points does not depend on which stops are used. Counting detours breaks that, so the exact DP is used then.

## D7. Duplicate IDs: median price
- 568 US IDs have several rows (487 of them with different prices), same station and rack, no date. Options: lowest, highest, mean, median, first or last row.
- Chosen: median. With no date there is no "latest" price. The lowest would favour stations that happen to have more rows, and one stale low price could steer the plan. The median is robust to one odd value. The rule is a script option.

## D8. Fuel defaults: start full, may finish empty, detours not counted
- A full start is the usual reading of the task. Because the first 500 miles then need no purchase, the response shows both `gallons_used` and `gallons_purchased`, and `start_fuel_fraction` can be set to 0.
- Detour miles are not counted by default (stops are at exits, and town-level locations make the detour length unreliable). `count_detour: true` turns it on.

## D9. Live checks through a temporary Actions branch
- This build workspace cannot reach the map and data services. A GitHub Actions job on a temporary branch downloads the public data and runs live trips. Nothing the Actions bot commits reaches `main`: results are copied in with a normal commit, then the branch is deleted.

## D10. GET endpoint as well as POST
- `GET /api/v1/route-plans/?start=...&finish=...` lets a reviewer try it from a browser. POST stays the main endpoint for JSON input.

## D11. mypy 2.4.1, not the newest
- django-stubs 6.1.3 (needed for strict typing of Django 6.1) supports mypy below 2.5, so mypy stays at 2.4.1. Every other package is at its latest stable version.
- python-dotenv loads `.env` so the development server works with no exported variables.

## D12. Census Gazetteer 2025
- The 2025 files exist (checked 17 Dec 2026) and are newer than 2024. They are pipe separated where earlier years used tabs; the reader handles both.

## D13. Exit matching rules
- The fuel list writes exits like "I-44, EXIT 283". The script matches road and exit number to OpenStreetMap motorway exits, and picks the one nearest the stop's town.
- Some states renumbered their exits. OSM keeps the earlier number in `old_ref`; both numbers are matched.
- An exit more than 15 miles from the edge of the town (its centre less its radius) is treated as a mismatch and the town is used. Before this rule, a few matches were clearly wrong (for example "Salisbury, MA, I-95 exit 60" matched the new exit 60, 24 miles south). The rule drops 17 of 3,445 matches.
- Options weighed: no distance limit (more wrong matches), a fixed 25-mile limit (lets renumbered exits through), a 10-mile limit (rejects real ones, for example Plateau, TX, which uses a Van Horn address 20 miles away).

## D14. Valhalla limit: pick OSRM above 925 miles
- Live check (17 Dec 2026): the public server's limit is 1,500,000 m. A trip 930.0 miles apart in a straight line worked; 931.6 miles was rejected with error 154. 1,500 km is 932.1 miles, but the server's distance maths differs slightly from ours, so the switch is at 925 miles. It is a setting.

## D15. US check: Census 1:5,000,000 outline
- The 1:20,000,000 file is too coarse at the borders: it puts Windsor, Ontario inside the US. The 1:5,000,000 file gets every border and coast test right (Windsor, Tijuana, Juarez, Nuevo Laredo and Sault Ste. Marie, Ontario outside; Detroit, Key West, Point Roberts and San Juan inside). A 1:500,000 national file is not published for 2024. The outline is 640 KB and a check takes about 0.3 ms.

## D16. Nominatim must not be limited to the US
- Live check: with `countrycodes=us`, "Toronto, Canada" returned a street in Bismarck, North Dakota. The geocoder will search without that filter and reject results outside the US, so the error is honest.

## D17. Census places named "Town of ..."
- The Census calls Pecos, TX "Town of Pecos city". The fuel list says "Pecos", so 5 stops fell back to the much larger county subdivision (24 miles of uncertainty). A leading "Town of", "City of", "Village of" or "Borough of" is now ignored when matching, and in the local geocoding table. Those 5 stops moved into the town (3.2 miles of uncertainty); nothing else changed.

## D18. Stops too vaguely placed are not used for planning
- A stop counts only if its location uncertainty is at most 15 miles (setting `MAX_STOP_UNCERTAINTY_MILES`). This leaves out the 13 stops placed only at a state centre and 1 more (Jacksonville, FL, 15.4 miles, a very large city). Planning with a stop that may be 20+ miles away would promise fuel where there may be none.
- Options weighed: no limit (uses state-centre guesses), 5 miles (drops many big-city stops that are fine on an interstate).

## D19. Data loaded once at start-up
- The stop file, the place table and the US outline are read when Django starts (`apps.py`), not on the first request. In a fresh process, reading the place table on the first lookup took about 125 ms; after start-up, geocoding a "City, ST" takes under 1 ms.

## D20. A time cost per fuel stop, $10 by default
- The strictly cheapest plan sometimes stops to buy a quarter of a gallon to save a cent (Los Angeles to New York: 15 stops). A trucking company would not drive like that.
- Each stop now carries a cost, `stop_cost_usd` (default $10), standing for the driver's time. The planner minimises fuel money plus stop costs, with the exact algorithm (D6); brute-force tests cover it. The stop cost is not money spent: it is not added to `fuel_cost_usd`, and the response says so. `stop_cost_usd=0` gives the strictly cheapest plan.
- Effect on Los Angeles to New York (same route): 15 stops and $700.27 of fuel at $0; 6 stops and $709.00 at $10. Planning time about 45 ms.
- Options weighed: $0 default (strictly cheapest, but looks unrealistic), a minimum purchase size (not provably optimal), a maximum number of stops (harder for the user to choose). Chosen: $10.

## D21. The empty-tank example starts at 5%
- With exactly 0 fuel the truck cannot reach any stop unless one is at the start, so the request fails with a clear error. The Postman example called "nearly empty" starts with 5% (25 miles).

## D22. Strict input, JSON only
- Unknown fields are rejected with a 400 that names them, in the body and in the query string. Otherwise a typo like `start_fuel` would be ignored and the user would get a plan for the default options without knowing.
- POST takes JSON only (415 for anything else). Coordinates may be sent as `{"lat": .., "lon": ..}` or as `"lat,lon"` text; both skip geocoding.
- Exception (added on 19 Dec, after the first live deploy): in the query string, tracking parameters (`utm_*`, `fbclid`, `gclid`) and platform parameters starting with `_` (Vercel adds `_vercel_share`) are ignored, because shared links pick them up and a shared link must still open. Any other unknown name is still a 400.
- Option ranges: fuel fractions 0 to 1, `max_offroute_miles` 0 to 10 (further than 10 miles is not "on the route"), `stop_cost_usd` 0 to 1,000.

## D23. One error shape and fixed status codes
- Every error is `{"error": {"code", "message", "details"}}`. 400 bad input, 404, 405, 415, 422 when the trip cannot be planned (place not found, outside the USA, same place, no road route, no fuel plan), 502 when an outside service fails, 504 when it times out, 500 for anything unexpected (logged, no internals shown).
- 422 rather than 400 for planning failures: the request is well formed, the trip itself is impossible. The `details` say why (for a fuel gap: the reason, the miles where it starts and ends, and a point near it).
- Planning errors also carry `meta`, so a 502 still shows which service was called.

## D24. Plans are stored under a fixed id, and the map page reads the stored plan
- The plan id is a hash of the request (start, finish, options) and the stop data version. The same request gives the same id and the same map link; new stop data gives new ids.
- Each plan is cached for a day. The map page (`map_url`) draws the stored plan, so opening it makes no routing call.
- Every request still runs the planner (with the route from cache when it is there), so `meta` always shows the real work done. A warm request is fast anyway (see the README numbers).
- Options weighed: a random id per request (the cache fills with copies), putting the whole plan in the map link (links of tens of KB), or caching whole responses (faster, but `meta` would only show a cache read).

## D25. Map page: Leaflet served by the app, OpenStreetMap tiles
- Leaflet 1.9.4 (the latest stable release; 2.0 is still in beta) is copied into the app's static files instead of loaded from a CDN, so the page works without a third-party script host. License kept beside it.
- Tiles come from tile.openstreetmap.org with the attribution its tile policy asks for. The page is light use (one person opening one plan).

## D26. Time spent on our side is reported apart from outside services
- `meta.outside_services_ms` is the time spent waiting on the geocoder and router (including the rate limit); `meta.our_side_ms` is the rest. This is the number the brief's "well under 200 ms" target is about. The stage timings are also sent as a `Server-Timing` header, so browser dev tools show them.

## D27. Links carry the request, not a stored plan (replaces the storage part of D24)
- On Vercel each server copy has its own disk, so a plan stored by one copy may not exist on the copy that serves the map link. The map link (`map_url`) and the app's share links now carry the request itself (`?start=...&finish=...` plus any option that is not the default). Any copy rebuilds the plan from it.
- Rebuilding costs no routing call while the route is cached (7 days, shared cache on Vercel, see D29), and about 20 to 100 ms of our own work. If the route has dropped out of the cache, the link still works, with one new routing call.
- The response gives the same text as `query`, so a client can build its own links.
- Options weighed: storing plans in the shared cache (links die when the entry is evicted), putting the whole plan in the link (tens of KB).

## D28. Place search from the local Census table
- The trip form searches places as the user types. Nominatim's usage policy forbids autocomplete, so the search runs on the same Census place table the geocoder already uses (31,847 places), with no outside call.
- Prefix search over sorted names (binary search), exact names first, then bigger places first. Size comes from each place's land area (the `radius_miles` column, added to `backend/data/us_places.csv` by `build_stops`; the rows themselves did not change). Consolidated cities answer to their common name ("Nashville" finds Nashville-Davidson).
- Every label it returns is one the geocoder resolves locally, so a trip picked from the list makes exactly one outside call: the route.

## D29. Hosting: Vercel Services, one project, region fra1
- One Vercel project with two services, the same setup as my earlier weather-routing app: the React build at `/`, Django at `/api/`. Services is in beta on Vercel; it is the documented way to ship a frontend and a Python backend as one deployment.
- Region fra1 (Frankfurt): close to the FOSSGIS Valhalla server in Germany, which every trip under 925 miles calls.
- Shared cache: Vercel's Runtime Cache, through Vercel's own `vercel-cache` package and a 50-line Django cache backend (`backend/config/vercel_cache.py`). Elsewhere (local, Docker) the file cache stays. The package's usage telemetry is switched off.
- Python 3.14 on Vercel: Vercel's documentation lists 3.12, 3.13 and 3.14. `.python-version` says 3.14 so Vercel uses it; CI tests 3.12, 3.14 and 3.15.
- Static files are served under `/api/static/`, because only `/api/` reaches Django.
- Limits, said plainly in the README: the Nominatim 1-per-second limit is kept per server copy, not across copies; a cold start adds a few hundred ms to the first request.

## D30. A small in-memory copy in front of the shared cache
- Found in the first live check: right after Los Angeles to New York was planned, a request on the same server copy one second later missed the Runtime Cache and fetched the route again (the shared cache is eventually consistent).
- Each server copy now keeps its last 100 cache entries in memory and reads them first. Same-copy repeats can no longer miss, and warm requests skip a network round trip to the cache. Another copy can still miss in the first second or so; that costs one extra routing call, never a wrong answer.

## D31. The public address
- `fuel-route-planner.vercel.app` belongs to another Vercel account, so the app lives at `fuel-stop-planner.vercel.app` (free, and it says what the app does). The project keeps the name "fuel-route-planner".
- The User-Agent sent to Valhalla, OSRM and Nominatim names that live address, as their usage policies ask, so the services can see who is calling.

## D32. One repository, two folders: backend/ and frontend/
- The Django project (code, tests, data files, `pyproject.toml`, `uv.lock`, `Dockerfile`) moved into `backend/`, next to `frontend/`. Files were moved with `git mv`, so `git log --follow` still shows their history.
- What spans both sides stays at the root: `docs/`, `postman/`, CI, `vercel.json`, `docker-compose.yml`, the `Makefile`, `.editorconfig`, the README and the licence.
- `make dev` installs both sides on first run and starts both servers; `make check` runs everything CI runs. `docker compose up` builds both images: nginx serves the React build on port 8080 and passes `/api/` to Django, the same one-address setup as on Vercel. CI runs the compose setup on every push.
- Vercel: the API service's root is now `backend/`; the Python version comes from `backend/.python-version`.
- Licence: MIT, the usual choice for a portfolio project that others may read and reuse.

## D33. New address and name (updates D31)
- The app now lives at `fuel-route-plan.vercel.app`, and the repository is `fuel-route-planner`. `fuel-stop-planner.vercel.app` stays attached to the same Vercel project, so links already shared keep working.
- The User-Agent sent to Valhalla, OSRM and Nominatim names the new address on Vercel (`fuel-route-planner/1.0 (+https://fuel-route-plan.vercel.app)`) and the repository when run locally or in Docker, as their usage policies ask.
- The README, the Postman collection's `baseUrl` and the link preview tags (`og:url`, `og:image`) use the new address. The Python package and the cache namespaces are renamed to `fuel-route-planner` too; the shared cache starts empty once, which costs one routing call per trip.

## D34. The redesigned interface
- Layout: the map fills the screen; the trip form and the result sit in one slim floating panel (400 px) on desktop and in a bottom sheet on phones, which drops to half height when a plan arrives so the route stays in view. A neutral palette with one accent (blue), Inter (self-hosted, so no font request leaves the site), soft borders and one shadow.
- Map: Leaflet with OpenStreetMap's standard tiles, turned grey with a CSS filter (and inverted for dark mode), so the route and the stops are the only colour on the map. OpenStreetMap's tile policy allows this light use with its attribution, which the map shows.
- Tried first: MapLibre GL with OpenFreeMap's Positron and Dark vector styles (free, no key). They look sharper, but Lighthouse (desktop preset, headless Chrome on a CI machine, which draws WebGL in software) scored performance 54 to 56, with 1.7 to 2.0 s of blocked main thread from the map. Leaflet draws images and needs no WebGL, so it keeps the page fast on any machine. CARTO's light and dark tiles were also considered, but their raster tiles now need an API key, which means an account.
- The map code (Leaflet, about 45 kB gzipped) loads as its own chunk after the panel has painted.
- Dark mode follows the system setting, for the panel and the map tiles. Motion is short and small, and turns off with the system's reduced-motion setting (the map then jumps instead of flying).
- The stop list replaces the table: each stop is a button, so hovering, focusing or clicking it highlights it on the map and moves the map to it; hovering a pin highlights its row. The pins are hidden from screen readers, because the list carries the same facts.
- With a plan on screen, the form folds into two buttons (Edit trip, New trip), so the headline numbers and the stops come first, which matters most in the half-height sheet on a phone.
- Keyboard: `/` jumps to the start field from anywhere (and opens the folded form), Ctrl or Cmd + Enter plans from any field.
