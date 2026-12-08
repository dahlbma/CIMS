import { FlaskConical } from 'lucide-react'
import type { StructureStatus } from '../api/types'

export function CompoundStructure({
  status,
  size = 'small',
}: {
  status: StructureStatus
  size?: 'small' | 'large'
}) {
  const isAvailable = status === 'VALID'
  return (
    <div
      className={`structure-preview structure-preview--${size} ${
        isAvailable ? 'structure-preview--available' : ''
      }`}
      aria-label={
        isAvailable ? 'Chemical structure available' : 'Chemical structure missing'
      }
    >
      <FlaskConical size={size === 'large' ? 58 : 22} aria-hidden="true" />
      {size === 'large' && (
        <span>
          {isAvailable
            ? 'Structure preview available'
            : status === 'INVALID'
              ? 'Structure could not be parsed'
              : 'Structure not yet imported'}
        </span>
      )}
    </div>
  )
}
