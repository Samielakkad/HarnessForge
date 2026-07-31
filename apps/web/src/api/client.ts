import type { components } from './schema'

export type Health = components['schemas']['HealthResponse']
export type Task = components['schemas']['TaskResponse']
export type Harness = components['schemas']['HarnessResponse']
export type Run = components['schemas']['RunResponse']
export type RunEvent = components['schemas']['EventResponse']
export type Evaluation = components['schemas']['EvaluationResponse']
export type GitHubImport = components['schemas']['GitHubImportResponse']
export type GitHubExport = components['schemas']['GitHubExportResponse']
export type GitHubImportRequest = components['schemas']['GitHubImportRequest']
export type HarnessCreateRequest = components['schemas']['HarnessCreateRequest']
export type Experiment = components['schemas']['ExperimentResponse']
export type ExperimentCreateRequest = components['schemas']['ExperimentCreateRequest']

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly detail: unknown,
  ) {
    super(message)
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (!headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  const response = await fetch(path, {
    ...init,
    headers,
  })
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null)
    throw new ApiError(`Request failed with HTTP ${String(response.status)}`, response.status, payload)
  }
  return response.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/api/health'),
  tasks: () => request<Task[]>('/api/tasks'),
  harnesses: () => request<Harness[]>('/api/harnesses'),
  runs: () => request<Run[]>('/api/runs'),
  run: (id: string) => request<Run>(`/api/runs/${id}`),
  events: (id: string) => request<RunEvent[]>(`/api/runs/${id}/events`),
  evaluation: (id: string) => request<Evaluation>(`/api/runs/${id}/evaluation`),
  seedDemo: () => request<components['schemas']['DemoResponse']>('/api/demo/seed', { method: 'POST' }),
  runDemo: () => request<components['schemas']['DemoResponse']>('/api/demo/run?wait=false', { method: 'POST' }),
  executeRun: (id: string) => request<Run>(`/api/runs/${id}/execute`, { method: 'POST' }),
  cancelRun: (id: string) => request<Run>(`/api/runs/${id}/cancel`, { method: 'POST' }),
  createRun: (taskKey: string, harnessId: string) =>
    request<Run>('/api/runs', {
      method: 'POST',
      body: JSON.stringify({ task_key: taskKey, harness_config_id: harnessId }),
    }),
  createHarness: (body: HarnessCreateRequest) =>
    request<Harness>('/api/harnesses', { method: 'POST', body: JSON.stringify(body) }),
  importGitHub: (body: GitHubImportRequest) =>
    request<GitHubImport>('/api/github/import', { method: 'POST', body: JSON.stringify(body) }),
  createTask: (manifest: Record<string, unknown>) =>
    request<Task>('/api/tasks', { method: 'POST', body: JSON.stringify({ manifest }) }),
  prepareExport: (runId: string) =>
    request<GitHubExport>(`/api/runs/${runId}/github-export`, { method: 'POST' }),
  experiments: () => request<Experiment[]>('/api/experiments'),
  createExperiment: (body: ExperimentCreateRequest) =>
    request<Experiment>('/api/experiments', { method: 'POST', body: JSON.stringify(body) }),
  executeExperiment: (id: string, wait = false) =>
    request<Experiment>(`/api/experiments/${id}/execute?wait=${String(wait)}`, { method: 'POST' }),
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError && typeof error.detail === 'object' && error.detail !== null) {
    const detail = 'detail' in error.detail ? error.detail.detail : error.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) return detail.map(String).join('; ')
    if (typeof detail === 'object' && detail !== null && 'message' in detail) return String(detail.message)
  }
  return error instanceof Error ? error.message : 'Unexpected request failure'
}
