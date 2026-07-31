import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { App } from './App'

function renderApp(path = '/') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.restoreAllMocks())

describe('HarnessForge application', () => {
  it('renders workspace evidence from API responses', async () => {
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      const path = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
      const body = path.endsWith('/api/health')
        ? {
            status: 'degraded', version: '0.1.0',
            database: { status: 'ok', detail: 'SQLite connection healthy' },
            artifact_store: { status: 'ok', detail: 'artifacts' },
            docker: { status: 'unavailable', detail: 'docker executable not found' },
            github: { status: 'degraded', detail: 'public reads' },
            provider: { status: 'ok', detail: 'fake provider' },
          }
        : path.endsWith('/api/tasks')
          ? [{ key: 'task:revision', id: 'task', revision: 'a'.repeat(64), title: 'Parser regression', manifest: {}, created_at: '2026-07-26T00:00:00Z' }]
          : []
      return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    }))

    renderApp()

    expect(await screen.findByRole('heading', { name: 'Home' })).toBeInTheDocument()
    expect(await screen.findByText('Ready with limits')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try the sample' })).toBeEnabled()
    expect(screen.getAllByRole('link', { name: 'New evaluation' }).length).toBeGreaterThan(0)
  })

  it('exposes an accessible GitHub import form', () => {
    renderApp('/tasks')

    expect(screen.getByRole('heading', { name: 'Add a GitHub task' })).toBeInTheDocument()
    expect(screen.getByLabelText('GitHub URL')).toHaveAttribute('type', 'url')
    expect(screen.getByLabelText('Test command')).toHaveValue('python -m pytest')
    expect(screen.getByRole('button', { name: 'Prepare task' })).toBeEnabled()
    expect(screen.getByText('Your computer stays protected')).toBeInTheDocument()
  })

  it('connects saved tasks and agent setups in the evaluation workflow', async () => {
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      const path = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
      const body = path.endsWith('/api/tasks')
        ? [{ key: 'task:revision', id: 'task', revision: 'a'.repeat(64), title: 'Parser regression', manifest: {}, created_at: '2026-07-26T00:00:00Z' }]
        : path.endsWith('/api/harnesses')
          ? [{ id: 'verify-v1', version: '1.0.0', name: 'Verification required' }]
          : []
      return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    }))

    renderApp('/runs/new')

    expect(await screen.findByRole('heading', { name: 'Start a new evaluation' })).toBeInTheDocument()
    expect(await screen.findByRole('option', { name: 'Parser regression' })).toBeInTheDocument()
    expect(await screen.findByRole('option', { name: 'Verification required - version 1.0.0' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start evaluation' })).toBeDisabled()
  })
})
