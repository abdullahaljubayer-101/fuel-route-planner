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
- 597 IDs have several prices, same station and rack, no date. Options: lowest, highest, mean, median, first or last row.
- Chosen: median. With no date there is no "latest" price. The lowest would favour stations that happen to have more rows, and one stale low price could steer the plan. The median is robust to one odd value. The rule is a script option.

## D8. Fuel defaults: start full, may finish empty, detours not counted
- A full start is the usual reading of the task. Because the first 500 miles then need no purchase, the response shows both `gallons_used` and `gallons_purchased`, and `start_fuel_fraction` can be set to 0.
- Detour miles are not counted by default (stops are at exits, and town-level locations make the detour length unreliable). `count_detour: true` turns it on.

## D9. Live checks through a temporary Actions branch
- This build workspace cannot reach the map and data services. A GitHub Actions job on a temporary branch downloads the public data and runs live trips. Nothing the Actions bot commits reaches `main`: results are copied in with a normal commit, then the branch is deleted.

## D10. GET endpoint as well as POST
- `GET /api/v1/route-plans/?start=...&finish=...` lets a reviewer try it from a browser. POST stays the main endpoint for JSON input.
