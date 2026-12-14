export function formatNumber(value: string | number | null): string {
  if (value === null || value === '') return '—'
  const number = Number(value)
  return Number.isFinite(number)
    ? new Intl.NumberFormat('en', { maximumFractionDigits: 6 }).format(number)
    : String(value)
}

export function formatMolecularWeight(
  value: string | number | null | undefined,
): string {
  if (value === null || value === undefined || value === '') return '—'
  const number = Number(value)
  return Number.isFinite(number)
    ? new Intl.NumberFormat('en', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }).format(number)
    : String(value)
}

export function formatQuantity(
  value: string | null,
  unit: string | null,
): string {
  if (value === null) return '—'
  return unit ? `${formatNumber(value)} ${unit}` : formatNumber(value)
}

export function formatDate(value: string | null): string {
  if (!value) return '—'
  const date = new Date(`${value}T00:00:00`)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(date)
}

export function formatDateTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

export function titleCase(value: string): string {
  return value
    .toLowerCase()
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (character) => character.toUpperCase())
}
