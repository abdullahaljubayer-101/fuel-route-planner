# Fuel stop data: where each stop is, and how sure we are

The fuel list (`backend/data/fuel-prices-for-be-assessment.csv`) has names, addresses, cities and prices, but no coordinates. `make data` (which runs `python manage.py build_stops` in `backend/`) turns it into `backend/data/stops.csv`, once, offline. The API only reads that file; it never geocodes a stop during a request.

The numbers below come from `backend/data/stops_report.json`, which the script writes every time it runs.

## Sources (all free, no key)

| Source | Used for |
| --- | --- |
| OpenStreetMap motorway exits (Overpass API, one query) | Stops whose address names an interstate exit, like "I-44, EXIT 283" |
| US Census Gazetteer 2025: places | Town and city centres, with land area |
| US Census Gazetteer 2025: county subdivisions | Townships, where the town is not a Census place |
| USGS GNIS populated places | Small unincorporated communities |
| US Census 2020 state centres of population | Last resort |
| US Census 2024 national outline (1:5,000,000) | The "is this in the USA?" check for start and finish |

Downloads go to `backend/data/raw/` (not committed). Running the script again gives the same file.

## Cleaning

| Step | Rows |
| --- | --- |
| Rows read | 8,151 |
| Rows with stray spaces (trimmed) | 1,428 |
| Bad or missing prices, bad IDs | 0 |
| Exact duplicate rows | 26 |
| IDs that appear more than once | 568 (487 with different prices, 227 with different names) |
| Non-US rows dropped (Canadian provinces) | 620 (ON 217, AB 180, BC 121, MB 42, SK 36, YT 8, QC 6, NS 6, NB 4) |
| Stations kept | 6,626 |

Duplicate IDs: one station per ID, with the median of its prices (see DECISIONS D7). Prices in the result run from $2.687 to $6.399.

## Placement, best source first

| Precision | Stops | How | Uncertainty |
| --- | --- | --- | --- |
| `exit` | 3,428 | Road and exit number matched to an OpenStreetMap motorway exit near the stop's town | 0.5 mi |
| `place` | 3,045 | Census place centre | radius of a circle with the place's land area (median 1.5 mi) |
| `cousub` | 74 | Census county subdivision centre | the same, from its land area (median 3.3 mi) |
| `gnis` | 66 | USGS populated place (no area given) | 2 mi, more when the name fits several places |
| `state` | 13 | State centre of population | 200 mi (not used for planning) |
| not placed | 0 | | |

- 3,672 addresses name an exit; 3,428 of them (93%) matched an OpenStreetMap exit. The rest use their town.
- An exit is accepted only within 15 miles of the edge of the stop's town. This catches renumbered exits (DECISIONS D13).
- When a name fits two Census places in one state, the larger is used. When it fits several GNIS communities close together, the stop goes between them and its uncertainty grows to cover all of them. 13 stops had candidates too far apart to choose; they use their exit if one matched, else the state centre.
- Uncertainty: median 0.5 mi, 90% of stops within 2.83 mi.
- The planner uses a stop only if its uncertainty is at most 15 miles (setting `MAX_STOP_UNCERTAINTY_MILES`). That leaves out the 13 state-centre stops and Jacksonville, FL (15.4 mi).

## Hand check against a real map

On 17 Dec 2026 I drew 50 stops at random (24 `exit`, 16 `place`, 5 `cousub`, 5 `gnis`, roughly in proportion) and compared each placed location with the fuel stations that OpenStreetMap shows around it (one Overpass query, within the larger of 3 miles and 1.5 x the stop's uncertainty). This is a comparison with OpenStreetMap data, not a survey of the real roadside; each row has a map link for a quick look.

What it shows:

- `exit` stops: 23 of 24 have a fuel station within 0.5 miles (their stated uncertainty). Where OpenStreetMap tags the same brand, 11 of 12 are within 0.5 miles. The two misses: Olive Branch, MS (nearest fuel 1.2 miles from the exit point) and Rutters #86, Frederick, MD (a Rutter's 1.4 miles away; the exit itself has an Exxon at 0.4).
- Town-level stops (`place`, `cousub`, `gnis`): where OpenStreetMap has the same brand nearby (14 stops), 12 are within the stop's stated uncertainty and 2 are slightly beyond it (Lewisport, KY: 0.67 vs 0.55 miles; Cotulla, TX: 1.04 vs 0.8).
- One stop has no fuel station in OpenStreetMap within 3 miles: Rutters #24, Brogue, PA (a GNIS community centre). Either OpenStreetMap lacks it or the station is outside the community.

| Precision | Stop | Town | Uncertainty (mi) | Nearest OSM fuel (mi) | Same brand in OSM (mi) | Map |
| --- | --- | --- | --- | --- | --- | --- |
| exit | PILOT TRAVEL CENTERS #48 | Glendale, KY | 0.5 | 0.23 | 0.24 | [map](https://www.openstreetmap.org/?mlat=37.594896&mlon=-85.868998#map=16/37.594896/-85.868998) |
| exit | TA DENVER EAST TRAVEL CENTER | Commerce City, CO | 0.5 | 0.43 | - | [map](https://www.openstreetmap.org/?mlat=39.778354&mlon=-104.904335#map=16/39.778354/-104.904335) |
| exit | SHELL FOOD MART | Cameron, MO | 0.5 | 0.26 | 0.26 | [map](https://www.openstreetmap.org/?mlat=39.753611&mlon=-94.219809#map=16/39.753611/-94.219809) |
| exit | REFUEL #1046 | Bishopville, SC | 0.5 | 0.19 | - | [map](https://www.openstreetmap.org/?mlat=34.194486&mlon=-80.280357#map=16/34.194486/-80.280357) |
| exit | SPEEDWAY #8749 | Flint, MI | 0.5 | 0.30 | 0.34 | [map](https://www.openstreetmap.org/?mlat=42.973116&mlon=-83.726093#map=16/42.973116/-83.726093) |
| exit | TRACK AND TRAVEL | Weatherford, TX | 0.5 | 0.15 | - | [map](https://www.openstreetmap.org/?mlat=32.727921&mlon=-97.817529#map=16/32.727921/-97.817529) |
| exit | EXPRESS STOP FOOD STORE #4647 | Saginaw, MI | 0.5 | 0.17 | - | [map](https://www.openstreetmap.org/?mlat=43.450592&mlon=-83.890835#map=16/43.450592/-83.890835) |
| exit | LOVES TRAVEL STOP #628 | Italy, TX | 0.5 | 0.09 | 0.20 | [map](https://www.openstreetmap.org/?mlat=32.197455&mlon=-96.898604#map=16/32.197455/-96.898604) |
| exit | KUM & GO #0370 | Gretna, NE | 0.5 | 0.16 | 0.16 | [map](https://www.openstreetmap.org/?mlat=41.146568&mlon=-96.158936#map=16/41.146568/-96.158936) |
| exit | CIRCLE K #2741328 | Hewitt, TX | 0.5 | 0.33 | - | [map](https://www.openstreetmap.org/?mlat=31.428221&mlon=-97.1903#map=16/31.428221/-97.1903) |
| exit | ROAD RANGER #236 | East Troy, WI | 0.5 | 0.17 | 0.22 | [map](https://www.openstreetmap.org/?mlat=42.791674&mlon=-88.385338#map=16/42.791674/-88.385338) |
| exit | MPC #99A | Hazelwood, MO | 0.5 | 0.50 | - | [map](https://www.openstreetmap.org/?mlat=38.770154&mlon=-90.40623#map=16/38.770154/-90.40623) |
| exit | LOVES TRAVEL STOP #529 | Oglesby, IL | 0.5 | 0.19 | 0.19 | [map](https://www.openstreetmap.org/?mlat=41.295199&mlon=-89.082755#map=16/41.295199/-89.082755) |
| exit | NEW DIXIE MART #19 | Whitakers, NC | 0.5 | 0.09 | - | [map](https://www.openstreetmap.org/?mlat=36.127276&mlon=-77.795106#map=16/36.127276/-77.795106) |
| exit | QUIKTRIP #7904 | Abilene, TX | 0.5 | 0.04 | 0.11 | [map](https://www.openstreetmap.org/?mlat=32.489828&mlon=-99.748756#map=16/32.489828/-99.748756) |
| exit | BLUE BIRD 3 EXPRESS | Olive Branch, MS | 0.5 | 1.17 | - | [map](https://www.openstreetmap.org/?mlat=34.976607&mlon=-89.864756#map=16/34.976607/-89.864756) |
| exit | RUTTERS #86 | Frederick, MD | 0.5 | 0.42 | 1.44 | [map](https://www.openstreetmap.org/?mlat=39.441179&mlon=-77.404152#map=16/39.441179/-77.404152) |
| exit | KUM & GO #0187 | Sherburn, MN | 0.5 | 0.29 | 0.29 | [map](https://www.openstreetmap.org/?mlat=43.665574&mlon=-94.729654#map=16/43.665574/-94.729654) |
| exit | LOVES TRAVEL STOP #833 | Ripley, NY | 0.5 | 0.18 | 0.18 | [map](https://www.openstreetmap.org/?mlat=42.261452&mlon=-79.745736#map=16/42.261452/-79.745736) |
| exit | ONE9 XPRESS FUEL #1349 | Van Horn, TX | 0.5 | 0.10 | 0.10 | [map](https://www.openstreetmap.org/?mlat=31.039648&mlon=-104.817697#map=16/31.039648/-104.817697) |
| exit | Circle K #4706799 | Bridgeview, IL | 0.5 | 0.28 | - | [map](https://www.openstreetmap.org/?mlat=41.798794&mlon=-87.801422#map=16/41.798794/-87.801422) |
| exit | ADEL TRUCK PLAZA | Adel, GA | 0.5 | 0.07 | - | [map](https://www.openstreetmap.org/?mlat=31.136028&mlon=-83.438938#map=16/31.136028/-83.438938) |
| exit | MR FUEL #715 | Foristell, MO | 0.5 | 0.12 | - | [map](https://www.openstreetmap.org/?mlat=38.816576&mlon=-90.954225#map=16/38.816576/-90.954225) |
| exit | DOWNIEVILLE FUEL STOP | Dumont, CO | 0.5 | 0.08 | - | [map](https://www.openstreetmap.org/?mlat=39.765837&mlon=-105.614645#map=16/39.765837/-105.614645) |
| place | SHEETZ #488 | Greenville, NC | 3.49 | 0.43 | 0.63 | [map](https://www.openstreetmap.org/?mlat=35.596431&mlon=-77.375256#map=14/35.596431/-77.375256) |
| place | LOVES TRAVEL STOP #268 | Atoka, OK | 1.62 | 0.25 | 1.46 | [map](https://www.openstreetmap.org/?mlat=34.386353&mlon=-96.131101#map=14/34.386353/-96.131101) |
| place | BLUE STAR | Flemington, NJ | 0.59 | 0.44 | - | [map](https://www.openstreetmap.org/?mlat=40.508641&mlon=-74.859869#map=14/40.508641/-74.859869) |
| place | SHELL | Lewisport, KY | 0.55 | 0.67 | 0.67 | [map](https://www.openstreetmap.org/?mlat=37.930668&mlon=-86.902816#map=14/37.930668/-86.902816) |
| place | SPEEDWAY #4633 | Roanoke, VA | 3.68 | 0.37 | - | [map](https://www.openstreetmap.org/?mlat=37.278458&mlon=-79.958174#map=14/37.278458/-79.958174) |
| place | PILOT TRAVEL CENTER #1132 | Brawley, CA | 1.6 | 0.11 | 1.43 | [map](https://www.openstreetmap.org/?mlat=32.978454&mlon=-115.528569#map=14/32.978454/-115.528569) |
| place | MAPCO #3009 | Corinth, MS | 3.1 | 1.63 | 2.60 | [map](https://www.openstreetmap.org/?mlat=34.948353&mlon=-88.513618#map=14/34.948353/-88.513618) |
| place | ALLSUPS CONVENIENCE #2056 | Memphis, TX | 0.85 | 0.49 | - | [map](https://www.openstreetmap.org/?mlat=34.726734&mlon=-100.541655#map=14/34.726734/-100.541655) |
| place | CASEYS #3245 | Freeman, SD | 0.69 | 0.50 | 0.50 | [map](https://www.openstreetmap.org/?mlat=43.347525&mlon=-97.430791#map=14/43.347525/-97.430791) |
| place | PETRO-CARD 24 #910210 | Clinton, MO | 1.7 | 0.82 | - | [map](https://www.openstreetmap.org/?mlat=38.371172&mlon=-93.768142#map=14/38.371172/-93.768142) |
| place | WALTON TRUCK STOP | Monroe, GA | 2.23 | 0.38 | - | [map](https://www.openstreetmap.org/?mlat=33.797481&mlon=-83.718728#map=14/33.797481/-83.718728) |
| place | PILOT #1105 | Bunkie, LA | 0.98 | 0.24 | - | [map](https://www.openstreetmap.org/?mlat=30.953661&mlon=-92.188111#map=14/30.953661/-92.188111) |
| place | PETRO-CARD 24 #910880 | Gallatin, MO | 0.94 | 0.45 | - | [map](https://www.openstreetmap.org/?mlat=39.910352&mlon=-93.964011#map=14/39.910352/-93.964011) |
| place | SPEEDWAY #7943 | Asheboro, NC | 2.69 | 0.60 | 0.90 | [map](https://www.openstreetmap.org/?mlat=35.702596&mlon=-79.80412#map=14/35.702596/-79.80412) |
| place | STRIPES #40535 | Cotulla, TX | 0.8 | 0.12 | 1.04 | [map](https://www.openstreetmap.org/?mlat=28.436376&mlon=-99.236711#map=14/28.436376/-99.236711) |
| place | CIRCLE K #2741318 | Dripping Springs, TX | 1.68 | 0.40 | 0.53 | [map](https://www.openstreetmap.org/?mlat=30.195936&mlon=-98.093701#map=14/30.195936/-98.093701) |
| cousub | GULF MART 5150 | Natick, MA | 2.18 | 0.20 | 0.20 | [map](https://www.openstreetmap.org/?mlat=42.284822&mlon=-71.348811#map=14/42.284822/-71.348811) |
| cousub | ALLTOWN FRESH | Livingston, NY | 3.49 | 2.29 | 3.41 | [map](https://www.openstreetmap.org/?mlat=42.138944&mlon=-73.797118#map=14/42.138944/-73.797118) |
| cousub | GULF OIL #5035 | Ludlow, MA | 2.94 | 0.89 | 0.89 | [map](https://www.openstreetmap.org/?mlat=42.183577&mlon=-72.457812#map=14/42.183577/-72.457812) |
| cousub | ALLTOWN MARKETS | Auburn, NH | 2.84 | 1.03 | - | [map](https://www.openstreetmap.org/?mlat=42.997059&mlon=-71.365806#map=14/42.997059/-71.365806) |
| cousub | SUNOCO- WALT WHITMAN PLAZA #7007 | Cherry Hill, NJ | 2.77 | 0.48 | - | [map](https://www.openstreetmap.org/?mlat=39.904611&mlon=-74.997#map=14/39.904611/-74.997) |
| gnis | KWIK TRIP #124 | De Forest, WI | 2 | 0.95 | 0.95 | [map](https://www.openstreetmap.org/?mlat=43.247769&mlon=-89.343728#map=14/43.247769/-89.343728) |
| gnis | 7-ELEVEN #40036 | Lanexa, VA | 2 | 0.16 | - | [map](https://www.openstreetmap.org/?mlat=37.423757&mlon=-76.901075#map=14/37.423757/-76.901075) |
| gnis | RUTTERS #24 | Brogue, PA | 2 | - | - | [map](https://www.openstreetmap.org/?mlat=39.871768&mlon=-76.48302#map=14/39.871768/-76.48302) |
| gnis | PETROL 9 W | Glenmont, NY | 2 | 1.03 | - | [map](https://www.openstreetmap.org/?mlat=42.604802&mlon=-73.769566#map=14/42.604802/-73.769566) |
| gnis | PILOT # 1134 | Orla, TX | 2 | 0.06 | 0.06 | [map](https://www.openstreetmap.org/?mlat=31.825126&mlon=-103.908806#map=14/31.825126/-103.908806) |

## Known limits

- A `place` stop sits at the town centre, not at the station. On a highway through a big town it can be a few miles off. The route search allows for this: a stop counts if its distance from the route, less its uncertainty, is within the limit.
- OpenStreetMap can miss an exit or keep an old number. Those stops fall back to their town.
- Prices are the ones in the file, not live prices.
