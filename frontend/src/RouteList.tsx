import { useState } from 'react'
import { ArrowRight, ChevronRight, Clock3, Flag, ShieldCheck, TriangleAlert } from 'lucide-react'
import { day, duration, riskDisplay, routeColors, time, type Checkpoint, type Route, type Trip } from './trip'

type Props = {
  trip: Trip
  selected: Route
  onSelect: (id: number) => void
  onInspect: (point: Checkpoint) => void
}

export default function RouteList({ trip, selected, onSelect, onInspect }: Props) {
  const [details, setDetails] = useState<number | null>(null)
  const recommended = trip.recommended_route_id
  return (
    <section className="route-list" aria-label="Route options">
      <div className="section-heading">Route options <span className="count">{trip.routes.length}</span></div>
      <p className="journey" title={trip.origin.name + ' to ' + trip.destination.name}>
        <span>{trip.origin.name.split(',')[0]}</span><ArrowRight size={14} /><span>{trip.destination.name.split(',')[0]}</span>
      </p>
      {trip.routes_saved_on && <p className="limited" role="status">Truck routing is unavailable. Showing routes saved on {trip.routes_saved_on}.</p>}
      {trip.routes.length < 3 && <p className="limited">The routing service returned fewer than three distinct truck routes.</p>}
      {trip.forecast_available === false && <p className="stale" role="status">Weather is unavailable. Route times and distances are available, but weather risk is unassessed. Select Find routes to retry.</p>}
      {trip.forecast_available !== false && recommended === null && <p role="alert" className="notice"><TriangleAlert size={18} />No travel. All routes have unsafe conditions. Try another departure.</p>}
      {trip.routes.map(route => {
        const { id, summary, checkpoints } = route
        const risk = riskDisplay(summary.max_risk)
        const active = id === selected.id
        const open = active && details === id
        return (
          <article key={id} className={'route-option' + (active ? ' selected' : '')}>
            <div className="route-row">
              <button className="route-select" type="button" aria-pressed={active} onClick={() => onSelect(id)}
                aria-label={['Route ' + id, recommended === id && 'Recommended', duration(summary.duration_seconds),
                  Math.round(summary.distance_miles) + ' miles', risk.label, 'ETA ' + day(summary.arrival_at) + ' ' + time(summary.arrival_at)]
                  .filter(Boolean).join(', ')}>
                <span className="route-name">
                  <i style={{ background: routeColors[id - 1] }} />Route {id}
                  {recommended === id && <span className="recommended"><ShieldCheck size={14} />Recommended</span>}
                </span>
                <span className="route-stats">
                  <strong>{duration(summary.duration_seconds)}</strong>
                  <span>{Math.round(summary.distance_miles)} mi</span>
                  <span className="risk"><i style={{ background: risk.color }} />{risk.label}{summary.max_risk && summary.max_risk !== 'NO_TRAVEL' && ' risk'}</span>
                </span>
                <span className="arrival"><Flag size={13} /> ETA {day(summary.arrival_at)}, {time(summary.arrival_at)}</span>
              </button>
              <button type="button" className="details-button" onClick={() => { onSelect(id); setDetails(open ? null : id) }}
                aria-expanded={open} aria-label={'Route ' + id + ' checkpoints'}><ChevronRight size={18} /></button>
            </div>
            {open && <div className="details">
              {summary.miles_by_risk && summary.average_risk != null && <p>
                {summary.max_risk === 'NO_TRAVEL' && <>{summary.miles_by_risk.NO_TRAVEL.toFixed(1)} no-travel mi · </>}
                {summary.miles_by_risk.SEVERE.toFixed(1)} severe mi · {summary.miles_by_risk.HIGH.toFixed(1)} high mi · {summary.average_risk.toFixed(2)} avg. risk
              </p>}
              <h3><Clock3 size={14} /> {checkpoints.length} checkpoints</h3>
              {checkpoints.map((point, index) =>
                <button key={index} type="button" onClick={() => onInspect(point)}>
                  <span>{point.mile.toFixed(1)} mi</span><span>{day(point.eta)}, {time(point.eta)}</span>
                  <span className="risk"><i style={{ background: riskDisplay(point.risk).color }} />{riskDisplay(point.risk).label}</span>
                </button>)}
            </div>}
          </article>
        )
      })}
    </section>
  )
}
