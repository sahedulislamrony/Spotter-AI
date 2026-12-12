import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'
import App from './App'

beforeEach(() => {
  window.history.replaceState(null, '', '/test')
  vi.stubGlobal('fetch', vi.fn<typeof fetch>())
})

it('checks the relative API endpoint and displays the result', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ status: 'ok' }))
  render(<App />)

  expect(screen.getByRole('status')).toHaveTextContent('Checking API')
  expect(screen.getByRole('button', { name: 'Run again' })).toBeDisabled()
  expect(await screen.findByText('API connected')).toBeVisible()
  expect(fetch).toHaveBeenCalledWith('/api/health/', expect.objectContaining({ cache: 'no-store' }))
  expect(screen.getByText('200')).toBeVisible()
  expect(screen.getByText('{"status":"ok"}')).toBeVisible()
  expect(screen.getByText(/^\d+ ms$/)).toBeVisible()
})

it('recovers from an unreachable API on retry', async () => {
  const user = userEvent.setup()
  vi.mocked(fetch)
    .mockRejectedValueOnce(new TypeError('Network error'))
    .mockResolvedValueOnce(Response.json({ status: 'ok' }))
  render(<App />)

  expect(await screen.findByText('No response from the API.')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Run again' }))
  expect(await screen.findByText('API connected')).toBeVisible()
  expect(screen.queryByText('No response from the API.')).not.toBeInTheDocument()
  expect(fetch).toHaveBeenCalledTimes(2)
})

it.each([
  [503, 'ok'],
  [200, 'unhealthy'],
] as const)('rejects HTTP %i with status %s', async (status, value) => {
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ status: value }, { status }))
  render(<App />)

  expect(await screen.findByText('API check failed')).toBeVisible()
  expect(screen.getByText(String(status))).toBeVisible()
})

it('reports non-JSON proxy errors and preserves the HTTP status', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(new Response('Bad gateway', { status: 502 }))
  render(<App />)

  expect(await screen.findByText('Expected a JSON response.')).toBeVisible()
  expect(screen.getByText('502')).toBeVisible()
})

it('reports a timeout and enables retry', async () => {
  vi.mocked(fetch).mockRejectedValueOnce(new DOMException('Timed out', 'TimeoutError'))
  render(<App />)

  expect(await screen.findByText('Request timed out after 5 seconds.')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Run again' })).toBeEnabled()
})
