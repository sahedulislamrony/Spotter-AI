import { apiBase } from './api'
import { useEffect, useId, useState } from 'react'
import { CircleDot, MapPin } from 'lucide-react'
import type { Place } from './trip'

type Props = { label: string; value: string; onChange: (value: string, place?: Place) => void }

export default function AddressField({ label, value, onChange }: Props) {
  const id = useId()
  const [editing, setEditing] = useState(false)
  const [places, setPlaces] = useState<Place[]>([])
  const [active, setActive] = useState(-1)
  const [message, setMessage] = useState('')
  const query = value.trim()
  const open = editing && query.length >= 3

  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    const timer = window.setTimeout(async () => {
      try {
        const response = await fetch(apiBase + '/api/locations/?' + new URLSearchParams({ q: query }), { signal: controller.signal })
        if (!response.ok) throw new Error()
        const results: Place[] = await response.json()
        if (controller.signal.aborted) return
        setPlaces(results)
        setMessage(results.length ? '' : 'No matches. Try adding a city or region.')
      } catch {
        if (!controller.signal.aborted) setMessage('Suggestions unavailable. You can enter the address manually.')
      }
    }, 300)
    return () => { clearTimeout(timer); controller.abort() }
  }, [open, query])

  function select(place: Place) {
    onChange(place.name, place)
    setEditing(false)
  }

  return <div className="address-field">
    <label>
      {label === 'Origin' ? <CircleDot className="start-icon" size={18} /> : <MapPin className="end-icon" size={19} />}
      <span>{label}</span>
      <input required maxLength={200} placeholder="City or address" autoComplete="off" role="combobox"
        aria-expanded={open} aria-autocomplete="list" aria-controls={open ? id : undefined}
        aria-activedescendant={open && active >= 0 ? id + '-' + active : undefined}
        value={value} onBlur={() => setEditing(false)} onChange={e => {
          onChange(e.target.value)
          setPlaces([])
          setMessage('Searching locations…')
          setActive(-1)
          setEditing(true)
        }} onKeyDown={e => {
          if (!open) return
          if (e.key === 'Escape') { e.preventDefault(); setEditing(false) }
          if (!places.length) return
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault()
            setActive(i => e.key === 'ArrowDown' ? Math.min(i + 1, places.length - 1) : i <= 0 ? places.length - 1 : i - 1)
          }
          if (e.key === 'Enter' && active >= 0) { e.preventDefault(); select(places[active]) }
        }} />
    </label>
    {open && <div className="address-menu">
      <ul id={id} role="listbox" aria-label={label + ' suggestions'}>
        {places.map((place, i) => <li key={place.name + place.lat + ',' + place.lon} id={id + '-' + i} role="option"
          aria-selected={active === i} onMouseDown={e => e.preventDefault()} onClick={() => select(place)}>
          <MapPin size={15} /><div><strong>{place.name.split(',')[0]}</strong><small>{place.name.split(',').slice(1).join(',').trim()}</small></div>
        </li>)}
      </ul>
      {message && <p role="status">{message}</p>}
    </div>}
  </div>
}
