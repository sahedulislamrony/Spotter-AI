import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { Crosshair, Layers, Minus, Plus, X } from 'lucide-react'
import { day, duration, riskDisplay, risks, routeColors, time, type Checkpoint, type Point, type Route, type Trip } from './trip'
import { weatherLayer } from './weather'
import Forecast from './Forecast'

type Props = {
  planId: number
  trip: Trip | null
  selected?: Route
  onSelect: (id: number) => void
  point: Checkpoint | null
  onInspect: (point: Checkpoint | null) => void
}

const latLng = ([lon, lat]: Point): L.LatLngTuple => [lat, lon]
const initialCenter: L.LatLngTuple = [40.15, -77.8]

function fit(map: L.Map, trip: Trip | null) {
  if (!trip) return map.setView(initialCenter, 7)
  const bounds = L.latLngBounds([])
  for (const route of trip.routes) {
    for (const point of route.geometry.coordinates) bounds.extend(latLng(point))
  }
  const small = map.getSize().x < 620
  map.fitBounds(bounds, {
    paddingTopLeft: small ? [56, 143] : [100, 166],
    paddingBottomRight: small ? [56, 196] : [105, 232],
    maxZoom: 15, animate: false,
  })
}

function drawRoutes(map: L.Map, trip: Trip, selected: Route, onSelect: Props['onSelect'], onInspect: Props['onInspect']) {
  const group = L.layerGroup().addTo(map)
  const routes = [...trip.routes.filter(r => r !== selected), selected]
  for (const route of routes) {
    const active = route === selected
    const path = route.geometry.coordinates.map(latLng)
    const color = routeColors[route.id - 1]
    const weight = active ? 6 : 4
    L.polyline(path, { color: '#fff', weight: weight + 3, opacity: 0.96, interactive: false }).addTo(group)
    L.polyline(path, { color, weight, opacity: active ? 1 : 0.88 })
      .on('click', () => onSelect(route.id)).addTo(group)
    for (const cp of route.checkpoints.slice(1, -1)) {
      L.circleMarker(latLng(cp.coordinates), {
        radius: active ? 6 : 4, weight: active ? 2.5 : 1.5, color: '#fff',
        fillColor: riskDisplay(cp.risk).color, fillOpacity: 1, bubblingMouseEvents: false,
      }).on('click', () => { onSelect(route.id); onInspect(cp) }).addTo(group)
    }
  }
  const checkpoints = selected.checkpoints
  const ends = [checkpoints[0], checkpoints[checkpoints.length - 1]]
  ends.forEach((cp, index) => {
    const name = (index ? trip.destination : trip.origin).name.split(',')[0]
    const label = document.createElement('div')
    label.className = 'pin-label'
    label.textContent = name
    const pin = document.createElement('div')
    pin.className = 'pin ' + (index ? 'destination' : 'origin')
    pin.textContent = index ? 'B' : 'A'
    label.style.setProperty('--risk', riskDisplay(cp.risk).color)
    pin.append(label)
    L.marker(latLng(cp.coordinates), {
      icon: L.divIcon({ className: 'endpoint', html: pin, iconSize: [32, 32], iconAnchor: [16, 35] }),
      title: name + ' · ' + riskDisplay(cp.risk).label + ' · ETA ' + day(cp.eta) + ', ' + time(cp.eta),
      zIndexOffset: 200,
    }).on('click', () => onInspect(cp)).addTo(group)
  })
  return group
}

export default function TripMap({ planId, trip, selected, onSelect, point, onInspect }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const [popupContent] = useState(() => document.createElement('div'))
  const mapRef = useRef<L.Map | null>(null)
  const overlay = useRef<ReturnType<typeof weatherLayer> | null>(null)
  const [showWeather, setShowWeather] = useState(true)
  const [timeline, setTimeline] = useState({ planId, hour: 0 })
  const hour = planId === timeline.planId ? timeline.hour : 0
  const setHour = useCallback((hour: number) => setTimeline({ planId, hour }), [planId])
  const [tileError, setTileError] = useState(false)

  useEffect(() => {
    const map = L.map(container.current!, {
      zoomControl: false, preferCanvas: true, zoomSnap: 0.25, attributionControl: false,
      renderer: L.canvas({ tolerance: 5 }),
    }).setView(initialCenter, 7)
    mapRef.current = map
    map.createPane('weather').style.zIndex = '350'
    const tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19 })
    tiles.on('tileerror', () => setTileError(true)).on('tileload', () => setTileError(false)).addTo(map)
    const observer = new ResizeObserver(() => map.invalidateSize())
    observer.observe(container.current!)
    return () => { observer.disconnect(); map.remove(); mapRef.current = null }
  }, [])

  useEffect(() => {
    const map = mapRef.current!
    fit(map, trip)
    const resize = () => fit(map, trip)
    map.on('resize', resize)
    return () => { map.off('resize', resize) }
  }, [trip])

  useEffect(() => {
    if (!trip || !selected) return
    const group = drawRoutes(mapRef.current!, trip, selected, onSelect, onInspect)
    return () => { group.remove() }
  }, [trip, selected, onSelect, onInspect])

  useEffect(() => {
    if (!trip?.heatmap || !showWeather) return
    overlay.current = weatherLayer(mapRef.current!, trip, trip.heatmap)
    return () => { overlay.current?.remove(); overlay.current = null }
  }, [trip, showWeather])

  useEffect(() => { overlay.current?.setHour(hour) }, [hour, showWeather, trip])

  useEffect(() => {
    if (!point) return
    const map = mapRef.current!
    const coords = latLng(point.coordinates)
    const footer = map.getContainer().parentElement?.querySelector('.map-footer')
    const bottom = footer ? map.getContainer().getBoundingClientRect().bottom - footer.getBoundingClientRect().top : 12
    const popup = L.popup({
      className: 'checkpoint-popup', closeButton: false, offset: [0, -9],
      autoPanPaddingTopLeft: [12, 12], autoPanPaddingBottomRight: [12, bottom + 8],
    }).setLatLng(coords).setContent(popupContent).openOn(map)
    const dismiss = () => onInspect(null)
    popup.on('remove', dismiss)
    const marker = L.circleMarker(coords, { color: '#14294d', radius: 10, fill: false, weight: 3, interactive: false }).addTo(map)
    return () => { popup.off('remove', dismiss); popup.remove(); marker.remove() }
  }, [point, popupContent, onInspect])

  const forecast = point?.station_id != null && trip?.heatmap?.stations[point.station_id]?.hourly[hour]
  return (
    <section className="map-area" aria-label="Trip map">
      <div className="map" ref={container} aria-label="Interactive route map" />
      {trip?.heatmap && <div className="map-key floating">
        <button className="weather-toggle" role="switch" aria-checked={showWeather} onClick={() => setShowWeather(!showWeather)}>
          <Layers size={17} /> Weather heatmap <span className="switch" />
        </button>
        <div className="legend">
          {Object.values(risks).map(risk => <span key={risk.label} className="risk"><i style={{ background: risk.color }} />{risk.label}</span>)}
        </div>
      </div>}
      <div className="map-buttons">
        <button className="floating" aria-label="Fit all routes" onClick={() => { onInspect(null); fit(mapRef.current!, trip) }}><Crosshair size={19} /></button>
        <div className="floating">
          <button aria-label="Zoom in" onClick={() => mapRef.current?.zoomIn()}><Plus size={20} /></button>
          <button aria-label="Zoom out" onClick={() => mapRef.current?.zoomOut()}><Minus size={20} /></button>
        </div>
      </div>
      {point && trip && createPortal(<aside className="reading" aria-label="Checkpoint weather">
        <button aria-label="Close checkpoint" className="close icon-button" onClick={() => onInspect(null)}><X size={17} /></button>
        <h3><span style={{ background: routeColors[(selected?.id ?? 1) - 1] }}>Route {selected?.id}</span> Mile {point.mile.toFixed(1)}</h3>
        <p>ETA {day(point.eta)}, {time(point.eta)}</p>
        {forecast ? <table><thead><tr><th>Weather</th><th>At arrival</th><th>+{hour}h</th></tr></thead>
          <tbody>
            <tr><th>Risk</th><td><i className="risk-dot" style={{ background: riskDisplay(point.risk).color }} />{riskDisplay(point.risk).label}</td><td><i className="risk-dot" style={{ background: risks[forecast.risk].color }} />{risks[forecast.risk].label}</td></tr>
            <tr><th>Wind (mph)</th><td>{point.wind_mph}</td><td>{forecast.wind_mph}</td></tr>
            <tr><th>Rain (in/h)</th><td>{point.rain_in_hr}</td><td>{forecast.rain_in_hr}</td></tr>
            <tr><th>Snow (in/h)</th><td>{point.snow_in_hr}</td><td>{forecast.snow_in_hr}</td></tr>
          </tbody>
        </table> : <p>Weather risk unassessed.</p>}
      </aside>, popupContent)}
      {trip && <div className="map-footer">
        {!point && <div className="map-routes floating" role="group" aria-label="Map route summaries">
          {trip.routes.map(({ id, summary }) =>
            <button key={id} aria-pressed={id === selected?.id} onClick={() => onSelect(id)}
              aria-label={'Show route ' + id + ', ' + duration(summary.duration_seconds) + ', ' + riskDisplay(summary.max_risk).label}
              title={riskDisplay(summary.max_risk).label + ' · ETA ' + day(summary.arrival_at) + ', ' + time(summary.arrival_at)}>
              <b style={{ background: routeColors[id - 1] }}>{id}</b>
              {duration(summary.duration_seconds)}
              <span>· {Math.round(summary.distance_miles)} mi</span>
            </button>)}
        </div>}
        {showWeather && trip.heatmap && <Forecast key={planId} heatmap={trip.heatmap} hour={hour} setHour={setHour} />}
      </div>}
      {tileError && <span className="tile-error">Some map tiles could not load.</span>}
      <div className="credits"><a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a> · <a href="https://open-meteo.com/">Open-Meteo</a></div>
    </section>
  )
}
