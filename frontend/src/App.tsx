import { useEffect, useState } from 'react'

export default function App() {
  const [status, setStatus] = useState('Checking API…')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/health/', { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok || (await response.json()).status !== 'ok') {
          throw new Error('Health check failed')
        }
        setStatus('API connected')
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('API unavailable')
      })
    return () => controller.abort()
  }, [])

  return (
    <main>
      <h1>Weather-Aware Truck Routing</h1>
      <p role="status">{status}</p>
    </main>
  )
}
