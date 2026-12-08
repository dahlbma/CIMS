import { titleCase } from '../utils/format'
import type { BottleStatus, StructureStatus } from '../api/types'

export function StatusBadge({ status }: { status: BottleStatus }) {
  return (
    <span className={`badge badge--status badge--${status.toLowerCase()}`}>
      {titleCase(status)}
    </span>
  )
}

export function TypeBadge({ type }: { type: string | null }) {
  return type ? (
    <span className="badge badge--type">{titleCase(type)}</span>
  ) : (
    <span className="badge badge--warning">Unclassified</span>
  )
}

export function StructureBadge({ status }: { status: StructureStatus }) {
  const label =
    status === 'VALID'
      ? 'Structure available'
      : status === 'MISSING'
        ? 'Structure missing'
        : titleCase(status)
  return (
    <span
      className={`badge ${
        status === 'VALID' ? 'badge--type' : 'badge--muted'
      }`}
    >
      {label}
    </span>
  )
}
