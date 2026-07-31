import { AlertTriangle, CheckCircle2, CircleDashed, Clock3, XCircle } from 'lucide-react'

const positive = new Set(['ok', 'completed', 'passed', 'prepared', 'ready'])
const negative = new Set(['failed', 'timed_out', 'cancelled', 'policy_blocked', 'unavailable'])

export function Status({ value }: { value: string }) {
  const Icon = positive.has(value)
    ? CheckCircle2
    : negative.has(value)
      ? XCircle
      : value === 'degraded'
        ? AlertTriangle
        : value === 'running' || value === 'evaluating' || value === 'preparing'
          ? Clock3
          : CircleDashed
  return (
    <span className={`status status-${positive.has(value) ? 'positive' : negative.has(value) ? 'negative' : value}`}>
      <Icon aria-hidden="true" size={14} />
      {value.replaceAll('_', ' ')}
    </span>
  )
}

export function EmptyState({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="empty-state">
      <CircleDashed aria-hidden="true" size={24} />
      <strong>{title}</strong>
      <span>{detail}</span>
    </div>
  )
}

export function ErrorState({ error }: { error: string }) {
  return (
    <div className="error-state" role="alert">
      <AlertTriangle aria-hidden="true" size={18} />
      <span>{error}</span>
    </div>
  )
}
