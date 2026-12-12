import { ArrowDownUp, CalendarDays, ChevronDown, LoaderCircle, Route, Weight } from 'lucide-react'
import AddressField from './AddressField'
import type { Draft } from './trip'

type Props = {
  draft: Draft
  onChange: (draft: Draft) => void
  onSubmit: () => void
  loading: boolean
  error: string
  expanded: boolean
  toggle: () => void
}

export default function TripForm({ draft, onChange, onSubmit, loading, error, expanded, toggle }: Props) {
  const change = (fields: Partial<Draft>) => onChange({ ...draft, ...fields })
  return (
    <form className="trip-form" onSubmit={e => { e.preventDefault(); onSubmit() }}>
      <button type="button" className="section-heading" onClick={toggle} aria-expanded={expanded}>
        Trip details <ChevronDown size={19} />
      </button>
      <div hidden={!expanded}>
        <div className="locations">
          <AddressField label="Origin" value={draft.origin}
            onChange={(origin, originPlace) => change({ origin, originPlace })} />
          <button type="button" className="swap icon-button" aria-label="Swap origin and destination"
            onClick={() => change({ origin: draft.destination, destination: draft.origin,
              originPlace: draft.destinationPlace, destinationPlace: draft.originPlace })}>
            <ArrowDownUp size={17} />
          </button>
          <AddressField label="Destination" value={draft.destination}
            onChange={(destination, destinationPlace) => change({ destination, destinationPlace })} />
        </div>
        <div className="form-row">
          <label>Departure
            <div className="input-box">
              <CalendarDays size={17} />
              <input type="datetime-local" required value={draft.departure} aria-label="Departure"
                onChange={e => change({ departure: e.target.value })} />
            </div>
          </label>
          <label>Load weight
            <div className="input-box">
              <Weight size={16} />
              <input type="number" min="0" required step="1" value={draft.weight} aria-label="Load weight" inputMode="numeric"
                onChange={e => change({ weight: e.target.value })} />
              <span>lb</span>
            </div>
          </label>
        </div>
        <fieldset className="spacing">
          <legend>Checkpoint spacing</legend>
          <div>{[10, 25, 50].map(miles =>
            <label key={miles}>
              <input type="radio" name="interval" checked={draft.interval === miles} onChange={() => change({ interval: miles })} />
              {miles} mi
            </label>)}</div>
        </fieldset>
        <button type="submit" className="primary" disabled={loading}>
          {loading ? <LoaderCircle size={18} className="spin" /> : <Route size={18} />}
          {loading ? 'Finding routes…' : 'Find routes'}
        </button>
        {error && <p className="notice" role="alert">{error}</p>}
      </div>
    </form>
  )
}
