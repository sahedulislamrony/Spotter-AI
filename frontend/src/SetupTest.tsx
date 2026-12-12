import { apiBase } from './api'
import { useEffect, useState } from 'react'

type Result = {
  ok: boolean
  httpStatus: number | null
  elapsed: number
  response: string
}

async function checkApi(signal: AbortSignal): Promise<Result> {
  const start = performance.now()
  const elapsed = () => Math.round(performance.now() - start)
  let httpStatus = null

  try {
    const response = await fetch(apiBase + '/api/health/', {
      signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
      cache: 'no-store',
      headers: { Accept: 'application/json' },
    })
    httpStatus = response.status
    const data = await response.json()
    return {
      ok: response.ok && data?.status === 'ok',
      httpStatus,
      elapsed: elapsed(),
      response: JSON.stringify(data),
    }
  } catch (error) {
    const timedOut = typeof error === 'object' && error !== null &&
      'name' in error && error.name === 'TimeoutError'
    const message = timedOut
      ? 'Request timed out after 5 seconds.'
      : httpStatus === null ? 'No response from the API.' : 'Expected a JSON response.'
    return { ok: false, httpStatus, elapsed: elapsed(), response: message }
  }
}

export default function SetupTest() {
  const [result, setResult] = useState<Result | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    checkApi(controller.signal).then((next) => {
      if (!controller.signal.aborted) setResult(next)
    })
    return () => controller.abort()
  }, [attempt])

  const status = !result ? 'Checking API…' : result.ok ? 'API connected' : 'API check failed'

  return (
    <main className="setup">
      <a href="/">Back to home</a>
      <h1>Setup test</h1>
      <p role="status" className={!result ? '' : result.ok ? 'success' : 'failure'}>
        {status}
      </p>
      <dl>
        <div><dt>Request</dt><dd><code>GET /api/health/</code></dd></div>
        <div><dt>HTTP status</dt><dd>{result?.httpStatus ?? '—'}</dd></div>
        <div><dt>Round trip</dt><dd>{result ? `${result.elapsed} ms` : '—'}</dd></div>
        <div><dt>Response</dt><dd><code>{result?.response ?? '—'}</code></dd></div>
      </dl>
      {result && !result.ok && <p>Check the Django and Vite logs with <code>make logs</code>, then retry.</p>}
      <button disabled={!result} onClick={() => {
        setResult(null)
        setAttempt((value) => value + 1)
      }}>
        Run again
      </button>
    </main>
  )
}
