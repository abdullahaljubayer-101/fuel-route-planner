// The shapes the Django API returns (see /api/docs/ for the full schema).

export type LocationSource = 'coordinates' | 'local' | 'nominatim'

export interface PlanLocation {
  query: string
  label: string
  lat: number
  lon: number
  source: LocationSource
}

export interface FuelStop {
  sequence: number
  opis_id: number
  name: string
  address: string
  city: string
  state: string
  lat: number
  lon: number
  location_precision: 'exit' | 'place' | 'cousub' | 'gnis'
  location_uncertainty_miles: number
  price_per_gallon: number
  route_mile: number
  off_route_miles: number
  gallons: number
  cost_usd: number
}

export interface PlanTotals {
  distance_miles: number
  gallons_used: number
  gallons_purchased: number
  fuel_cost_usd: number
  stops: number
  candidate_stops: number
}

export interface PlanAssumptions {
  tank_range_miles: number
  miles_per_gallon: number
  start_fuel_gallons: number
  end_fuel_gallons: number
  max_offroute_miles: number
  count_detour: boolean
  stop_cost_usd: number
}

export interface RouteGeometry {
  type: 'Feature'
  geometry: { type: 'LineString'; coordinates: [number, number][] }
  properties: { role: 'route' }
}

export interface PlanMeta {
  external_calls: Record<string, number>
  cache: Record<string, string>
  timings_ms: Record<string, number>
  outside_services_ms: number
  our_side_ms: number
}

export interface Plan {
  plan_id: string
  map_url: string
  query: string
  start: PlanLocation
  finish: PlanLocation
  route: {
    distance_miles: number
    duration_hours: number
    provider: 'valhalla' | 'osrm'
    profile: 'truck' | 'car'
  }
  fuel_stops: FuelStop[]
  totals: PlanTotals
  assumptions: PlanAssumptions
  geojson: { type: 'FeatureCollection'; features: [RouteGeometry, ...unknown[]] }
  attribution: string[]
  meta: PlanMeta
}

export interface PlaceMatch {
  label: string
  name: string
  state: string
  lat: number
  lon: number
  radius_miles: number
}

export interface ApiErrorBody {
  error: { code: string; message: string; details?: Record<string, unknown> }
}
