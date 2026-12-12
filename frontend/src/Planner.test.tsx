import { useState } from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'
import App from './App'
import Forecast from './Forecast'
import { day, time, type Trip } from './trip'

// Canvas rendering and tile requests run in the browser checks, outside jsdom.
vi.mock('./TripMap', () => ({ default: () => null }))

const start = new Date('2030-06-12T12:00:00Z')
const times = Array.from({ length: 49 }, (_, h) => new Date(+start + 3600000 * h).toISOString())
const hourly = times.map((_, h) => ({ wind_mph: h, rain_in_hr: 0, snow_in_hr: 0, risk: 'LOW' as const }))
const trip: Trip = {
  origin: { name: 'Wilmington' }, destination: { name: 'Pittsburgh' },
  load_weight_lb: 32000, interval_miles: 25, departure_at: times[0],
  recommended_route_id: 2,
  routes: [1, 2, 3].map(id => ({
    id, geometry: { type: 'LineString', coordinates: [[-75, 39], [-80, 40]] },
    checkpoints: [0, 1].map(i => ({ coordinates: [-75 - i * 5, 39 + i], mile: 300 * i, station_id: i, eta: times[i], ...hourly[i] })),
    summary: {
      duration_seconds: id * 3600, distance_miles: 300, arrival_at: times[id], max_risk: 'LOW',
      average_risk: 0, miles_by_risk: { LOW: 300, MODERATE: 0, HIGH: 0, SEVERE: 0, NO_TRAVEL: 0 },
    },
  })),
  heatmap: { times, stations: [{ coordinates: [-75, 39], hourly }, { coordinates: [-80, 40], hourly }] },
}

beforeEach(() => {
  window.history.replaceState(null, '', '/')
  vi.stubGlobal('fetch', vi.fn().mockImplementation(async () => Response.json(trip)))
})

it('plans the editable Wilmington trip, selects the recommendation and exposes route details', async () => {
  const user = userEvent.setup()
  render(<App />)
  expect(await screen.findByText('Recommended')).toBeVisible()
  expect(fetch).toHaveBeenCalledTimes(1)
  const [url, options] = vi.mocked(fetch).mock.calls[0]
  expect(url).toBe('/api/routes/')
  expect(options?.method).toBe('POST')
  const body = JSON.parse(String(options?.body))
  expect(body).toMatchObject({
    origin: '251 Little Falls Dr, Wilmington, DE 19808', destination: 'Pittsburgh, PA',
    load_weight_lb: 32000, interval_miles: 25,
  })
  expect(body.departure_at).toMatch(/Z$/)
  expect(screen.getByRole('button', { name: /Route 2, Recommended/ })).toHaveAttribute('aria-pressed', 'true')
  await user.click(screen.getByRole('button', { name: 'Route 1 checkpoints' }))
  expect(screen.getByText('2 checkpoints')).toBeVisible()
  expect(screen.getByText(day(times[1]) + ', ' + time(times[1]))).toBeVisible()
  expect(screen.getByRole('button', { name: /Route 1, 1h/ })).toHaveAttribute('aria-pressed', 'true')
  expect(fetch).toHaveBeenCalledTimes(1)
})

it('closes previously open checkpoints when only the load changes', async () => {
  const user = userEvent.setup()
  render(<App />)
  const details = await screen.findByRole('button', { name: 'Route 2 checkpoints' })
  await user.click(details)
  expect(details).toHaveAttribute('aria-expanded', 'true')
  fireEvent.change(screen.getByLabelText('Load weight'), { target: { value: '40001' } })
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ ...trip, load_weight_lb: 40001 }))
  await user.click(screen.getByRole('button', { name: 'Find routes' }))
  await waitFor(() => expect(screen.queryByText('2 checkpoints')).toBeNull())
  expect(screen.getByRole('button', { name: 'Route 2 checkpoints' })).toHaveAttribute('aria-expanded', 'false')
})

it('submits the edited form, swapped locations and selected interval, then handles validation errors', async () => {
  const user = userEvent.setup()
  render(<App />)
  await screen.findByText('Recommended')
  const origin = screen.getByLabelText('Origin')
  await user.clear(origin)
  await user.type(origin, 'Boston, MA')
  await user.click(screen.getByLabelText('Swap origin and destination'))
  await user.click(screen.getByLabelText('10 mi'))
  fireEvent.change(screen.getByLabelText('Load weight'), { target: { value: '45000' } })
  fireEvent.change(screen.getByLabelText('Departure'), { target: { value: '2030-12-11T07:15' } })
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ destination: ['Location not found.'] }, { status: 400 }))
  await user.click(screen.getByText('Find routes'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Location not found.')
  expect(JSON.parse(String(vi.mocked(fetch).mock.calls[1][1]?.body))).toEqual({
    origin: 'Pittsburgh, PA', destination: 'Boston, MA', load_weight_lb: 45000,
    interval_miles: 10, departure_at: new Date('2030-12-11T07:15').toISOString(),
  })
  expect(screen.getByText(/Showing the previous trip/)).toBeVisible()
  await user.click(screen.getByText('Find routes'))
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
})

it('never recommends a blocked route or assumes three options exist', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({
    ...trip, recommended_route_id: null, routes: [{
      ...trip.routes[0], summary: { ...trip.routes[0].summary, max_risk: 'NO_TRAVEL' },
    }],
  }))
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('No travel')
  expect(screen.queryByText('Recommended')).toBeNull()
  expect(screen.getByText(/fewer than three distinct truck routes/)).toBeVisible()
  expect(screen.getByRole('button', { name: /Route 1, .*No travel/ })).toBeVisible()
})

it('recovers from a failed initial request without losing the origin', async () => {
  vi.mocked(fetch).mockRejectedValueOnce(new TypeError('Connection refused'))
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Cannot reach the planner')
  expect(screen.getByLabelText('Origin')).toHaveValue('251 Little Falls Dr, Wilmington, DE 19808')
  await userEvent.click(screen.getByText('Find routes'))
  expect(await screen.findByText('Recommended')).toBeVisible()
})

it.each([
  [502, { detail: 'valhalla1.openstreetmap.de returned HTTP 400.' }, 'Please try again'],
  [400, { destination: ['unexpected provider diagnostic'] }, 'Location not found'],
  [422, { detail: 'unexpected provider diagnostic' }, 'Try a nearby street address'],
])('only shows planner guidance for failed requests (%i)', async (status, body, guidance) => {
  vi.mocked(fetch).mockResolvedValueOnce(Response.json(body, { status: Number(status) }))
  render(<App />)
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent(String(guidance))
  expect(alert).not.toHaveTextContent(/HTTP|openstreetmap|unexpected provider diagnostic/)
})

it('shows unassessed routes during a forecast outage and restores rankings on retry', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({
    ...trip, forecast_available: false, heatmap: null, recommended_route_id: null,
    routes: trip.routes.map(route => ({
      ...route, summary: { ...route.summary, max_risk: null, miles_by_risk: undefined, average_risk: undefined },
      checkpoints: route.checkpoints.map(({ coordinates, eta, mile }) => ({ coordinates, eta, mile, risk: null })),
    })),
  }))
  render(<App />)
  expect(await screen.findByText(/weather risk is unassessed/i)).toBeVisible()
  expect(screen.queryByText('Recommended')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Route 1 checkpoints' }))
  expect(screen.getByText('2 checkpoints')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Find routes' }))
  expect(await screen.findByText('Recommended')).toBeVisible()
})

function Timeline() {
  const [hour, setHour] = useState(0)
  return <Forecast heatmap={trip.heatmap!} hour={hour} setHour={setHour} />
}

it('scrubs and plays through hour 48 locally, stops and can restart', () => {
  vi.useFakeTimers()
  try {
    render(<Timeline />)
    const slider = screen.getByRole('slider')
    fireEvent.change(slider, { target: { value: '47' } })
    expect(screen.getByText('47 mph')).toBeVisible()
    fireEvent.click(screen.getByLabelText('Play forecast'))
    act(() => vi.advanceTimersByTime(750))
    expect(slider).toHaveValue('48')
    expect(screen.getByText('48 mph')).toBeVisible()
    fireEvent.click(screen.getByLabelText('Play forecast'))
    expect(slider).toHaveValue('0')
    fireEvent.click(screen.getByLabelText('Pause forecast'))
    act(() => vi.advanceTimersByTime(1000))
    expect(slider).toHaveValue('0')
    expect(fetch).not.toHaveBeenCalled()
  } finally {
    vi.useRealTimers()
  }
})
