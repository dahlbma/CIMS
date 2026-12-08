import { AlertTriangle, LoaderCircle, RefreshCw, SearchX } from 'lucide-react'
import type { ReactNode } from 'react'

export function LoadingState({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="state-panel" role="status">
      <LoaderCircle className="spin" size={28} aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}

export function ErrorState({
  error,
  onRetry,
}: {
  error: Error
  onRetry?: () => void
}) {
  return (
    <div className="state-panel state-panel--error" role="alert">
      <AlertTriangle size={28} aria-hidden="true" />
      <strong>Unable to load this view</strong>
      <span>{error.message}</span>
      {onRetry && (
        <button className="button button--secondary" onClick={onRetry}>
          <RefreshCw size={16} aria-hidden="true" />
          Try again
        </button>
      )}
    </div>
  )
}

export function EmptyState({
  title = 'No results',
  children,
}: {
  title?: string
  children?: ReactNode
}) {
  return (
    <div className="state-panel state-panel--empty">
      <SearchX size={30} aria-hidden="true" />
      <strong>{title}</strong>
      {children && <span>{children}</span>}
    </div>
  )
}
