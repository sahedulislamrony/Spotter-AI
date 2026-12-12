import L from 'leaflet'
import { risks, type Route, type Trip } from './trip'

type Sample = { point: L.Point; station: number }

// At close zoom, extend each reading halfway to the next checkpoint along
// the road. These are draw positions only, never additional weather readings.
function fillGaps(map: L.Map, route: Route, spacingMiles: number, samples: Sample[]) {
  const { coordinates } = route.geometry
  const stops = route.checkpoints
  let previous = L.latLng(coordinates[0][1], coordinates[0][0])
  let traveled = 0
  let next = spacingMiles
  let index = 0
  for (const [lon, lat] of coordinates) {
    const current = L.latLng(lat, lon)
    const length = previous.distanceTo(current) / 1609.344
    while (next < traveled + length) {
      while (index + 1 < stops.length && next > (stops[index].mile + stops[index + 1].mile) / 2) index++
      if (Math.abs(stops[index].mile - next) > spacingMiles / 2) {
        const t = (next - traveled) / length
        const point = map.latLngToContainerPoint([
          previous.lat + (lat - previous.lat) * t, previous.lng + (lon - previous.lng) * t,
        ])
        const station = stops[index].station_id
        if (station != null) samples.push({ point, station })
      }
      next += spacingMiles
    }
    traveled += length
    previous = current
  }
}

// The canvas travels with the map pane while panning. Only its screen positions
// need refreshing after a move, and only its colors change during playback.
export function weatherLayer(map: L.Map, trip: Trip, heatmap: NonNullable<Trip['heatmap']>) {
  const canvas = L.DomUtil.create('canvas', 'weather-canvas leaflet-zoom-hide', map.getPane('weather'))
  const ctx = canvas.getContext('2d')!
  let frame = 0
  let hour = 0
  const stations = heatmap.stations
  const levels = Object.keys(risks)
  let samples: Sample[] = []
  let radius = 0

  function paint() {
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    // Paint more dangerous readings last where nearby checkpoints overlap.
    samples.sort((a, b) =>
      levels.indexOf(stations[a.station].hourly[hour].risk) - levels.indexOf(stations[b.station].hourly[hour].risk))
    for (const { point: { x, y }, station } of samples) {
      const reading = stations[station].hourly[hour]
      const color = risks[reading.risk].color
      const intensity = Math.min(1, Math.max(reading.wind_mph / 25, reading.rain_in_hr / 0.1, reading.snow_in_hr / 0.5))
      ctx.globalAlpha = 0.32 + 0.68 * intensity
      const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius)
      gradient.addColorStop(0, color + 'ef')
      gradient.addColorStop(0.5, color + '72')
      gradient.addColorStop(1, color + '00')
      ctx.fillStyle = gradient
      ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2)
    }
  }

  function reposition() {
    const size = map.getSize()
    canvas.width = size.x
    canvas.height = size.y
    L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]))
    samples = stations.map(({ coordinates: [lon, lat] }, station) => ({
      point: map.latLngToContainerPoint([lat, lon]), station,
    }))
    // Use the corridor's scale so panning alone never changes the sampling density.
    const anchor = samples[0].point
    const meters = map.distance(map.containerPointToLatLng(anchor), map.containerPointToLatLng(anchor.add([100, 0])))
    const milesPerPixel = meters / 1609.344 / 100
    radius = Math.max(38, Math.min(150, trip.interval_miles * 1.12 / milesPerPixel))
    if (trip.interval_miles > radius * milesPerPixel) {
      for (const route of trip.routes) fillGaps(map, route, radius * milesPerPixel * 0.75, samples)
    }
    const visible = L.bounds([-radius, -radius], [size.x + radius, size.y + radius])
    samples = samples.filter(sample => visible.contains(sample.point))
    paint()
  }

  map.on('moveend resize', reposition)
  reposition()
  return {
    setHour(next: number) {
      hour = next
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(paint)
    },
    remove() {
      cancelAnimationFrame(frame)
      map.off('moveend resize', reposition)
      canvas.remove()
    },
  }
}
