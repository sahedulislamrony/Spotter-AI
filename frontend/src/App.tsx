import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react'
import { CircleHelp, CloudSun, Clock3, X } from 'lucide-react'
import { exampleTrip, fetchTrip, TripPlanningError, risks, type Checkpoint, type Draft, type Trip } from './trip'
import TripForm from './TripForm'
import TripMap from './TripMap'
import RouteList from './RouteList'
import SetupTest from './SetupTest'

function Header() {
  const guide = useRef<HTMLDialogElement>(null)
  const zone = new Intl.DateTimeFormat('en', { timeZoneName: 'short' }).formatToParts().find(part => part.type === 'timeZoneName')?.value
  return (
    <header className="app-header">
      <div className="brand">
        <svg width="32" height="26" viewBox="0 0 32 26" aria-hidden="true">
          <circle cx="5" cy="6" r="4.6" fill="#ff6676" />
          <circle cx="5" cy="18" r="4.6" fill="#05b89b" />
          <circle cx="16" cy="18" r="4.6" fill="#60cacc" />
          <circle cx="27" cy="18" r="4.6" fill="#abe2e6" />
        </svg>spotter
      </div>
      <h1>Route planner</h1>
      <span className="zone"><Clock3 size={16} />Local time ({zone})</span>
      <button className="guide-link" onClick={() => guide.current?.showModal()}><CircleHelp size={17} />Risk guide</button>
      <dialog ref={guide} aria-labelledby="guide-title">
        <button className="close icon-button" aria-label="Close risk guide" onClick={() => guide.current?.close()}><X size={18} /></button>
        <h2 id="guide-title"><CloudSun size={24} />Weather risk guide</h2>
        <p>Each checkpoint uses the highest risk from wind, rain and snow at the truck’s estimated arrival.</p>
        <table>
          <thead><tr><th>Risk</th><th>Wind<br />mph</th><th>Rain<br />in/hr</th><th>Snow<br />in/hr</th></tr></thead>
          <tbody>{Object.values(risks).map(({ label, color }, i) =>
            <tr key={label}>
              <th><span className="risk"><i style={{ background: color }} />{label}</span></th>
              <td>{['<25', '25–<35', '35–<45', '45–<55', '≥55'][i]}</td>
              <td>{['<0.1', '0.1–<0.25', '0.25–<0.5', '0.5–1', '>1'][i]}</td>
              <td>{['<0.5', '0.5–<1', '1–<2', '2–3', '>3'][i]}</td>
            </tr>)}</tbody>
        </table>
        <section className="load-note"><h3>Heavy loads</h3>
        <p>Above 30,000 lb, wind of 45 mph or more means no travel. Above 40,000 lb, wind from 35 to under 45 mph is severe.</p></section>
        <h3>How routes are ranked</h3>
        <p>Routes with no-travel checkpoints are excluded. The recommendation favors fewer severe miles, then fewer high miles, lower average risk and finally shorter travel time.</p>
        <p>Map dots show risk at arrival. Heatmap colors show risk at the selected hour. Shading varies with weather intensity and overlapping samples. Peak readings are the maximum values across all routes for that hour. Times use your device’s time zone.</p>
      </dialog>
    </header>
  )
}

function Planner() {
  const [draft, setDraft] = useState(exampleTrip)
  const [trip, setTrip] = useState<Trip | null>(null)
  const [planId, setPlanId] = useState(0)
  const [routeId, setRouteId] = useState(1)
  const [point, setPoint] = useState<Checkpoint | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [expanded, setExpanded] = useState(true)
  const [dirty, setDirty] = useState(false)
  const request = useRef<AbortController | null>(null)
  const selected = trip?.routes.find(r => r.id === routeId)
  const select = useCallback((id: number) => { setRouteId(id); setPoint(null) }, [])

  async function submit(input: Draft) {
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setLoading(true)
    setError('')
    try {
      const result = await fetchTrip(input, controller.signal)
      if (controller.signal.aborted) return
      setPlanId(id => id + 1)
      setTrip(result)
      setDirty(false)
      select(result.recommended_route_id ?? result.routes[0].id)
      if (window.innerWidth <= 760) setExpanded(false)
    } catch (e) {
      if (controller.signal.aborted) return
      setExpanded(true)
      setError(e instanceof TypeError ? 'Cannot reach the planner. Check your connection and try again.'
        : e instanceof TripPlanningError ? e.message : 'We couldn’t finish planning this trip. Please try again.')
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  const loadExample = useEffectEvent(() => submit(draft))
  useEffect(() => {
    const timer = window.setTimeout(() => loadExample(), 0)
    return () => { window.clearTimeout(timer); request.current?.abort() }
  }, [])

  function edit(input: Draft) {
    request.current?.abort()
    setLoading(false)
    setError('')
    setDraft(input)
    setDirty(true)
  }

  function inspect(cp: Checkpoint) {
    setPoint(cp)
    if (window.innerWidth <= 760) window.scrollTo({ top: 0 })
  }

  return (
    <div className="planner">
      <Header />
      <main className="workspace">
        <aside className="sidebar" aria-label="Plan a trip">
          <TripForm draft={draft} onChange={edit} onSubmit={() => submit(draft)} loading={loading}
            error={error} expanded={expanded} toggle={() => setExpanded(!expanded)} />
          {trip && dirty && <p className="stale">Showing the previous trip. Find routes to apply your changes.</p>}
          {trip && selected && <RouteList key={planId}
            trip={trip} selected={selected} onSelect={select} onInspect={inspect} />}
          {!trip && loading && <div className="pending" role="status">Checking truck routes and weather…
            <div /><div /><div />
          </div>}
        </aside>
        <TripMap planId={planId} trip={trip} selected={selected} onSelect={select} point={point} onInspect={setPoint} />
      </main>
    </div>
  )
}

export default function App() {
  return /^\/test\/?$/.test(window.location.pathname) ? <SetupTest /> : <Planner />
}
