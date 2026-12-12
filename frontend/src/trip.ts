import { apiBase } from './api'
export const risks = {
  LOW: { label: 'Low', color: '#0baf80' },
  MODERATE: { label: 'Moderate', color: '#e6b21b' },
  HIGH: { label: 'High', color: '#f47b26' },
  SEVERE: { label: 'Severe', color: '#e4434c' },
  NO_TRAVEL: { label: 'No travel', color: '#8b3aaa' },
} as const

export type Risk = keyof typeof risks
export function riskDisplay(risk: Risk | null) {
  return risk === null ? { label: 'Unassessed', color: '#677585' } : risks[risk]
}
export type Point = [number, number]
export type Reading = { wind_mph: number; rain_in_hr: number; snow_in_hr: number; risk: Risk }
export type Checkpoint = Partial<Omit<Reading, 'risk'>> & { coordinates: Point; risk: Risk | null; station_id?: number; eta: string; mile: number }
export type Route = {
  id: number
  geometry: { type: 'LineString'; coordinates: Point[] }
  checkpoints: Checkpoint[]
  summary: {
    distance_miles: number
    duration_seconds: number
    arrival_at: string
    miles_by_risk?: Record<Risk, number>
    average_risk?: number
    max_risk: Risk | null
  }
}
export type Trip = {
  origin: { name: string }
  destination: { name: string }
  departure_at: string
  interval_miles: number
  load_weight_lb: number
  routes_saved_on?: string | null
  recommended_route_id: number | null
  routes: Route[]
  forecast_available?: boolean
  heatmap: null | { times: string[]; stations: { coordinates: Point; hourly: Reading[] }[] }
}
export type Place = { name: string; lat: number; lon: number }
export type Draft = {
  originPlace?: Place
  destinationPlace?: Place
  origin: string
  destination: string
  departure: string
  weight: string
  interval: number
}

export function exampleTrip(): Draft {
  const date = new Date()
  date.setHours(date.getHours() + 1, 0, 0, 0)
  return {
    origin: '251 Little Falls Dr, Wilmington, DE 19808', destination: 'Pittsburgh, PA', weight: '32000', interval: 25,
    departure: new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16),
  }
}

export const routeColors = ['#2663ed', '#8353c6', '#52708c']
export const time = (iso: string) => new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
export const day = (iso: string) => new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
export function duration(seconds: number) {
  const minutes = Math.max(1, Math.round(seconds / 60))
  return minutes < 60 ? minutes + ' min' : Math.floor(minutes / 60) + 'h ' + minutes % 60 + 'm'
}

export class TripPlanningError extends Error {}

function tripErrorMessage(status: number, data: Record<string, unknown> | null) {
  if (status === 422) {
    return data?.detail === 'This route is too long. Choose a closer stop.'
      ? 'This route is too long. Choose a closer stop.'
      : 'We couldn’t find a truck route between these stops. Try a nearby street address.'
  }
  if (status === 400 && data && typeof data === 'object') {
    if (data.departure_at) {
      const issue = Array.isArray(data.departure_at) && data.departure_at[0]
      return issue === 'Choose a current or future departure.'
        ? 'Choose a current or future departure.'
        : 'Choose a departure within the available forecast window.'
    }
    if (data.destination || data.origin || data.origin_coordinates || data.destination_coordinates) {
      const issue = Array.isArray(data.destination) && data.destination[0]
      if (issue === 'Both locations resolve to the same place.' || issue === 'Choose a destination different from the origin.') {
        return 'Choose two different stops.'
      }
      return 'Location not found. Enter a city and state or select a street address from the suggestions.'
    }
    if (data.load_weight_lb) return 'Enter a load weight of zero or more whole pounds.'
    if (data.interval_miles) return 'Choose a checkpoint spacing of 10, 25, or 50 miles.'
    return 'Check your trip details and try again.'
  }
  for (const service of ['Location search', 'Truck routing', 'Weather forecast']) {
    if (data?.detail === service + ' timed out. Please try again.' || data?.detail === service + ' is unavailable. Please try again.') {
      return service + ' is temporarily unavailable. Please try again in a moment.'
    }
  }
  return 'We couldn’t finish planning this trip. Please try again in a moment.'
}

export async function fetchTrip(draft: Draft, signal: AbortSignal): Promise<Trip> {
  const response = await fetch(apiBase + '/api/routes/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    signal: AbortSignal.any([signal, AbortSignal.timeout(90000)]),
    body: JSON.stringify({
      origin: draft.origin.trim(), destination: draft.destination.trim(),
      origin_coordinates: draft.originPlace && { lat: draft.originPlace.lat, lon: draft.originPlace.lon },
      destination_coordinates: draft.destinationPlace && { lat: draft.destinationPlace.lat, lon: draft.destinationPlace.lon },
      departure_at: new Date(draft.departure).toISOString(),
      load_weight_lb: Number(draft.weight), interval_miles: draft.interval,
    }),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new TripPlanningError(tripErrorMessage(response.status, data))
  }
  const routesOnly = data?.forecast_available === false && data.heatmap === null && data.recommended_route_id === null
  if (!data?.routes?.length || (!routesOnly && (data.heatmap?.times?.length !== 49 || !data.heatmap?.stations?.length))) {
    throw new TripPlanningError('We couldn’t load the full trip. Please try again.')
  }
  return data
}
