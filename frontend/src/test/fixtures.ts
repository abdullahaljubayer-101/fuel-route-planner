import type { Plan } from '../api/types'

export function makePlan(overrides: Partial<Plan> = {}): Plan {
  return {
    plan_id: 'abc123',
    map_url: 'http://localhost/api/v1/route-plans/map/?start=Dallas%2C+TX&finish=Denver%2C+CO',
    query: 'start=Dallas%2C+TX&finish=Denver%2C+CO',
    start: { query: 'Dallas, TX', label: 'Dallas, TX', lat: 32.79, lon: -96.77, source: 'local' },
    finish: { query: 'Denver, CO', label: 'Denver, CO', lat: 39.76, lon: -104.88, source: 'local' },
    route: { distance_miles: 882.2, duration_hours: 13.16, provider: 'valhalla', profile: 'truck' },
    fuel_stops: [
      {
        sequence: 1,
        opis_id: 333,
        name: 'QUIKTRIP #333',
        address: 'I-135, EXIT 31',
        city: 'Newton',
        state: 'KS',
        lat: 38.05,
        lon: -97.34,
        location_precision: 'exit',
        location_uncertainty_miles: 0.5,
        price_per_gallon: 2.949,
        route_mile: 395.5,
        off_route_miles: 0.01,
        gallons: 38.22,
        cost_usd: 112.71,
      },
      {
        sequence: 2,
        opis_id: 444,
        name: 'PILOT #444',
        address: 'I-70, EXIT 53',
        city: 'Colby',
        state: 'KS',
        lat: 39.39,
        lon: -101.05,
        location_precision: 'exit',
        location_uncertainty_miles: 0.5,
        price_per_gallon: 3.099,
        route_mile: 640.2,
        off_route_miles: 0.2,
        gallons: 5,
        cost_usd: 15.5,
      },
    ],
    totals: {
      distance_miles: 882.2,
      gallons_used: 88.22,
      gallons_purchased: 43.22,
      fuel_cost_usd: 128.21,
      stops: 2,
      candidate_stops: 90,
    },
    assumptions: {
      tank_range_miles: 500,
      miles_per_gallon: 10,
      start_fuel_gallons: 50,
      end_fuel_gallons: 0,
      max_offroute_miles: 2,
      count_detour: false,
      stop_cost_usd: 10,
    },
    geojson: {
      type: 'FeatureCollection',
      features: [
        {
          type: 'Feature',
          geometry: {
            type: 'LineString',
            coordinates: [
              [-96.77, 32.79],
              [-97.34, 38.05],
              [-104.88, 39.76],
            ],
          },
          properties: { role: 'route' },
        },
      ],
    },
    attribution: ['Routing by Valhalla on the FOSSGIS public server'],
    meta: {
      external_calls: { valhalla: 1, total: 1 },
      cache: { route: 'miss' },
      timings_ms: { total_ms: 1225.4 },
      outside_services_ms: 1180,
      our_side_ms: 45.4,
    },
    ...overrides,
  }
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
