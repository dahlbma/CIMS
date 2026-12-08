import { FlaskConical } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { StructureStatus } from '../api/types'

export function CompoundStructure({
  cimsId,
  status,
  size = 'small',
}: {
  cimsId: number
  status: StructureStatus
  size?: 'small' | 'large'
}) {
  const isAvailable = status === 'VALID'
  const [image, setImage] = useState<{
    cimsId: number
    size: 'small' | 'large'
    url: string | null
    failed: boolean
  } | null>(null)

  useEffect(() => {
    if (!isAvailable) return
    let active = true
    let objectUrl: string | null = null
    const dimensions = size === 'large' ? [640, 360] : [180, 120]
    api
      .structureImage(cimsId, dimensions[0], dimensions[1])
      .then((blob) => {
        if (!active) return
        objectUrl = URL.createObjectURL(blob)
        setImage({ cimsId, size, url: objectUrl, failed: false })
      })
      .catch(() => {
        if (active) setImage({ cimsId, size, url: null, failed: true })
      })
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [cimsId, isAvailable, size])
  const currentImage =
    image?.cimsId === cimsId && image.size === size ? image : null

  return (
    <div
      className={`structure-preview structure-preview--${size} ${
        isAvailable ? 'structure-preview--available' : ''
      }`}
      aria-label={isAvailable ? 'Chemical structure image' : 'Chemical structure missing'}
    >
      {isAvailable && currentImage?.url && !currentImage.failed ? (
        <img
          className="structure-preview__image"
          src={currentImage.url}
          alt={`Structure for CIMS ${cimsId}`}
        />
      ) : (
        <>
          <FlaskConical size={size === 'large' ? 58 : 22} aria-hidden="true" />
          {size === 'large' && (
            <span>
              {currentImage?.failed
                ? 'Structure image could not be rendered'
                : isAvailable
                  ? 'Rendering structure…'
                  : status === 'INVALID'
                    ? 'Structure could not be parsed'
                    : status === 'UNSUPPORTED'
                      ? 'No source SMILES available'
                      : 'Structure not yet imported'}
            </span>
          )}
        </>
      )}
    </div>
  )
}
