import { FlaskConical } from 'lucide-react'
import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client'
import type { StructureStatus } from '../api/types'

const POPOVER_MARGIN = 12
const POPOVER_GAP = 12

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
  const previewId = useId()
  const previewRef = useRef<HTMLDivElement>(null)
  const popoverRef = useRef<HTMLDivElement>(null)
  const [isHovered, setIsHovered] = useState(false)
  const [isFocused, setIsFocused] = useState(false)
  const [isDismissed, setIsDismissed] = useState(false)
  const [popoverPosition, setPopoverPosition] = useState<{
    left: number
    top: number
  } | null>(null)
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
  const previewIsVisible =
    size === 'small' &&
    isAvailable &&
    Boolean(currentImage?.url) &&
    !currentImage?.failed &&
    (isHovered || isFocused) &&
    !isDismissed

  useLayoutEffect(() => {
    if (!previewIsVisible) return
    const anchor = previewRef.current
    const popover = popoverRef.current
    if (!anchor || !popover) return

    function updatePosition() {
      if (!anchor || !popover) return
      const anchorRect = anchor.getBoundingClientRect()
      const popoverRect = popover.getBoundingClientRect()
      const viewportWidth =
        window.innerWidth || popoverRect.width + POPOVER_MARGIN * 2
      const viewportHeight =
        window.innerHeight || popoverRect.height + POPOVER_MARGIN * 2
      const left = Math.max(
        POPOVER_MARGIN,
        Math.min(
          anchorRect.left + anchorRect.width / 2 - popoverRect.width / 2,
          viewportWidth - popoverRect.width - POPOVER_MARGIN,
        ),
      )
      const hasRoomBelow =
        anchorRect.bottom + POPOVER_GAP + popoverRect.height <=
        viewportHeight - POPOVER_MARGIN
      const preferredTop = hasRoomBelow
        ? anchorRect.bottom + POPOVER_GAP
        : anchorRect.top - POPOVER_GAP - popoverRect.height
      const top = Math.max(
        POPOVER_MARGIN,
        Math.min(
          preferredTop,
          viewportHeight - popoverRect.height - POPOVER_MARGIN,
        ),
      )
      setPopoverPosition({ left, top })
    }

    updatePosition()
    window.addEventListener('resize', updatePosition)
    window.addEventListener('scroll', updatePosition, true)
    return () => {
      window.removeEventListener('resize', updatePosition)
      window.removeEventListener('scroll', updatePosition, true)
    }
  }, [previewIsVisible])

  return (
    <>
      <div
        ref={previewRef}
        className={`structure-preview structure-preview--${size} ${
          isAvailable ? 'structure-preview--available' : ''
        }`}
        aria-label={
          isAvailable
            ? `Chemical structure preview for CIMS ${cimsId}`
            : 'Chemical structure missing'
        }
        aria-describedby={previewIsVisible ? previewId : undefined}
        tabIndex={
          size === 'small' && currentImage?.url && !currentImage.failed
            ? 0
            : undefined
        }
        onMouseEnter={() => {
          setIsHovered(true)
          setIsDismissed(false)
        }}
        onMouseLeave={() => setIsHovered(false)}
        onFocus={() => {
          setIsFocused(true)
          setIsDismissed(false)
        }}
        onBlur={() => setIsFocused(false)}
        onKeyDown={(event) => {
          if (event.key === 'Escape') {
            setIsDismissed(true)
          }
        }}
      >
        {isAvailable && currentImage?.url && !currentImage.failed ? (
          <img
            className="structure-preview__image"
            src={currentImage.url}
            alt={`Structure for CIMS ${cimsId}`}
          />
        ) : (
          <>
            <FlaskConical
              size={size === 'large' ? 58 : 22}
              aria-hidden="true"
            />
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
      {previewIsVisible &&
        currentImage?.url &&
        createPortal(
          <div
            ref={popoverRef}
            id={previewId}
            className={`structure-preview-popover ${
              popoverPosition
                ? ''
                : 'structure-preview-popover--positioning'
            }`}
            role="tooltip"
            style={popoverPosition ?? undefined}
          >
            <img
              className="structure-preview-popover__image"
              src={currentImage.url}
              alt={`Enlarged structure for CIMS ${cimsId}`}
            />
          </div>,
          document.body,
        )}
    </>
  )
}
