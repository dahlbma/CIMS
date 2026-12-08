import { ChevronLeft, ChevronRight } from 'lucide-react'

export function Pagination({
  total,
  limit,
  offset,
  onChange,
}: {
  total: number
  limit: number
  offset: number
  onChange: (offset: number) => void
}) {
  if (total <= limit) return null
  const start = total === 0 ? 0 : offset + 1
  const end = Math.min(offset + limit, total)

  return (
    <div className="pagination">
      <span>
        Showing <strong>{start.toLocaleString()}</strong>–
        <strong>{end.toLocaleString()}</strong> of{' '}
        <strong>{total.toLocaleString()}</strong>
      </span>
      <div className="pagination__actions">
        <button
          className="icon-button"
          aria-label="Previous page"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - limit))}
        >
          <ChevronLeft size={18} />
        </button>
        <button
          className="icon-button"
          aria-label="Next page"
          disabled={offset + limit >= total}
          onClick={() => onChange(offset + limit)}
        >
          <ChevronRight size={18} />
        </button>
      </div>
    </div>
  )
}
