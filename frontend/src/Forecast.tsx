import { useEffect, useState, type CSSProperties } from 'react'
import { CloudRain, CloudSun, Pause, Play, Snowflake, Wind } from 'lucide-react'
import { day, time, type Trip } from './trip'

type Props = { heatmap: NonNullable<Trip['heatmap']>; hour: number; setHour: (hour: number) => void }

export default function Forecast({ heatmap, hour, setHour }: Props) {
  const [playing, setPlaying] = useState(false)
  const times = heatmap.times
  const end = times.length - 1
  const readings = heatmap.stations.map(station => station.hourly[hour])
  const peak = (key: 'wind_mph' | 'rain_in_hr' | 'snow_in_hr') => Math.max(...readings.map(r => r[key]))

  useEffect(() => {
    if (!playing) return
    const timer = window.setTimeout(() => {
      setHour(hour + 1)
      if (hour + 1 === end) setPlaying(false)
    }, 750)
    return () => window.clearTimeout(timer)
  }, [playing, hour, end, setHour])

  function seek(value: number) {
    setPlaying(false)
    setHour(value)
  }

  return (
    <section className="forecast floating" aria-label="Weather forecast">
      <div className="forecast-heading">
        <h2><CloudSun size={20} /> Weather forecast</h2>
        <output htmlFor="hour">{day(times[hour])}, {time(times[hour])} <b>+{hour}h</b></output>
      </div>
      <div className="peaks">
        <span>Route peaks</span>
        <span><Wind size={15} /> Wind <b>{peak('wind_mph')} mph</b></span>
        <span><CloudRain size={15} /> Rain <b>{peak('rain_in_hr')} in/h</b></span>
        <span><Snowflake size={15} /> Snow <b>{peak('snow_in_hr')} in/h</b></span>
      </div>
      <div className="timeline">
        <button className="play" aria-label={playing ? 'Pause forecast' : 'Play forecast'}
          onClick={() => { if (hour === end) setHour(0); setPlaying(!playing) }}>
          {playing ? <Pause size={17} fill="currentColor" /> : <Play size={17} fill="currentColor" />}
        </button>
        <div className="track">
          <input type="range" min="0" max={end} value={hour} id="hour" aria-label="Forecast hour"
            aria-valuetext={hour + ' hours after departure, ' + time(times[hour])}
            style={{ '--progress': (hour / end * 100) + '%' } as CSSProperties}
            onChange={e => seek(e.target.valueAsNumber)} />
          <div className="ticks">
            {[0, 6, 12, 18, 24, 30, 36, 42, 48].map(t =>
              <button type="button" key={t} className={t === hour ? 'current' : ''} onClick={() => seek(t)}>
                {t === 0 ? '0h' : '+' + t + 'h'}
              </button>)}
          </div>
        </div>
      </div>
    </section>
  )
}
