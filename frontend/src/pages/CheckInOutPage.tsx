import {
  ArrowRightLeft,
  Barcode,
  Boxes,
  CheckCircle2,
  CircleAlert,
  RotateCcw,
  ScanLine,
  UserRound,
} from 'lucide-react'
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from 'react'
import { api } from '../api/client'
import type { Bottle } from '../api/types'
import { useAuth } from '../auth/context'
import { isAdminRole } from '../auth/roles'
import { PageHeader } from '../components/PageHeader'
import { normalizeScannedBarcode } from '../utils/barcode'
import {
  playScannerSound,
  prepareScannerSounds,
  type ScannerSound,
} from '../utils/scannerAudio'

type Feedback = {
  tone: 'success' | 'error'
  title: string
  message: string
}

function messageFrom(caught: unknown, fallback: string): string {
  return caught instanceof Error ? caught.message : fallback
}

export function CheckInOutPage() {
  const { principal } = useAuth()
  const isAdmin = isAdminRole(principal?.role)
  const inputRef = useRef<HTMLInputElement>(null)
  const [scan, setScan] = useState('')
  const [bottle, setBottle] = useState<Bottle | null>(null)
  const [isProcessing, setIsProcessing] = useState(false)
  const [feedback, setFeedback] = useState<Feedback | null>(null)
  const [soundError, setSoundError] = useState<string | null>(null)

  useEffect(() => {
    if (!isAdmin) return
    prepareScannerSounds()
    inputRef.current?.focus()
  }, [isAdmin])

  useEffect(() => {
    if (isAdmin && !isProcessing) {
      inputRef.current?.focus()
      inputRef.current?.select()
    }
  }, [bottle, isAdmin, isProcessing])

  function signal(sound: ScannerSound): void {
    void playScannerSound(sound).catch(() => {
      setSoundError(
        sound === 'success'
          ? 'The transaction succeeded, but the success sound could not be played.'
          : 'The transaction failed, but the failure sound could not be played.',
      )
    })
  }

  function resetCycle(): void {
    setBottle(null)
    setScan('')
    setFeedback(null)
    setSoundError(null)
  }

  async function submitScan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const scannedBarcode = normalizeScannedBarcode(scan)
    if (!scannedBarcode || isProcessing) return

    setIsProcessing(true)
    setScan('')
    setFeedback(null)
    setSoundError(null)
    try {
      if (!bottle) {
        const scannedBottle = await api.bottle(scannedBarcode)
        setBottle(scannedBottle)
        return
      }

      const destination =
        await api.subLocationByScannerLabel(scannedBarcode)
      if (
        destination.kind !== 'USER' &&
        bottle.location_type !== null &&
        !destination.accepted_location_types.includes(
          bottle.location_type,
        )
      ) {
        throw new Error(
          `Wrong location. Bottle ${bottle.bottle_id} has location type ` +
            `${bottle.location_type}, but ${destination.name} does not accept it.`,
        )
      }

      if (destination.kind === 'USER') {
        await api.checkoutBottle(bottle.bottle_id, destination.id)
      } else {
        await api.checkinBottle(bottle.bottle_id, destination.id)
      }

      const action =
        destination.kind === 'USER' ? 'Checked out' : 'Checked in'
      setFeedback({
        tone: 'success',
        title: `${action} ${bottle.bottle_id}`,
        message: `${bottle.compound_name} is now at ${destination.name}.`,
      })
      signal('success')
    } catch (error) {
      const message = messageFrom(
        error,
        'The barcode transaction could not be completed.',
      )
      setFeedback({
        tone: 'error',
        title: 'Transaction failed',
        message,
      })
      signal('failure')
    } finally {
      if (bottle) setBottle(null)
      setIsProcessing(false)
    }
  }

  if (!isAdmin) {
    return (
      <div className="page-stack">
        <PageHeader
          eyebrow="Bottle handling"
          title="Administrator access required"
          description="Check-in and check-out transactions are restricted to CIMS administrators."
        />
        <div className="notice notice--warning">
          Sign in with an administrator API credential to scan bottles.
        </div>
      </div>
    )
  }

  const awaitingDestination = bottle !== null

  return (
    <div className="page-stack scanner-page">
      <PageHeader
        eyebrow="Store-room workflow"
        title="Check-in / Check-out"
        description="Scan a bottle, then scan a box to check it in or a user barcode to check it out."
      />

      <section
        className={`scanner-card ${
          awaitingDestination
            ? 'scanner-card--awaiting-destination'
            : 'scanner-card--awaiting-bottle'
        }`}
      >
        <div className="scanner-stage-heading" aria-live="polite">
          <div className="scanner-stage-heading__icon">
            {awaitingDestination ? (
              <ArrowRightLeft size={31} aria-hidden="true" />
            ) : (
              <ScanLine size={31} aria-hidden="true" />
            )}
          </div>
          <div>
            <span className="scanner-stage-heading__step">
              Step {awaitingDestination ? '2' : '1'} of 2
            </span>
            <h2>
              {awaitingDestination
                ? 'Scan the location barcode'
                : 'Scan the bottle barcode'}
            </h2>
            <p>
              {awaitingDestination
                ? 'Use a box barcode to check in, or a user barcode to check out.'
                : 'The scanner should send Enter after the barcode.'}
            </p>
          </div>
        </div>

        {bottle && (
          <div className="scanner-bottle">
            <div className="scanner-bottle__identity">
              <Barcode size={22} aria-hidden="true" />
              <div>
                <span>Bottle</span>
                <strong className="mono">{bottle.bottle_id}</strong>
              </div>
            </div>
            <div className="scanner-bottle__detail">
              <span>Compound</span>
              <strong>{bottle.compound_name}</strong>
            </div>
            <div className="scanner-bottle__detail">
              <span>Current location</span>
              <strong>{bottle.sub_location_name}</strong>
            </div>
            <div className="scanner-bottle__detail">
              <span>Location type</span>
              <strong>{bottle.location_type ?? 'Unclassified'}</strong>
            </div>
          </div>
        )}

        <form className="scanner-form" onSubmit={submitScan}>
          <label htmlFor="scanner-barcode">
            {awaitingDestination
              ? 'Location barcode'
              : 'Bottle barcode'}
          </label>
          <div className="scanner-input">
            <Barcode size={25} aria-hidden="true" />
            <input
              ref={inputRef}
              id="scanner-barcode"
              value={scan}
              onChange={(event) => setScan(event.target.value)}
              placeholder={
                awaitingDestination
                  ? 'Scan box or user barcode'
                  : 'Scan bottle barcode'
              }
              aria-describedby="scanner-hint"
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={67}
              autoFocus
              disabled={isProcessing}
              required
            />
            <button
              type="submit"
              className="button button--primary"
              disabled={isProcessing || !scan.trim()}
            >
              {isProcessing
                ? 'Checking…'
                : awaitingDestination
                  ? 'Use location'
                  : 'Use bottle'}
            </button>
          </div>
          <p id="scanner-hint" className="scanner-hint">
            Leave this field focused while working with the wireless
            scanner. It is ready again after every completed or failed
            transaction.
          </p>
        </form>

        <div className="scanner-legend">
          <div>
            <Boxes size={18} aria-hidden="true" />
            <span>Box barcode</span>
            <strong>Check in</strong>
          </div>
          <div>
            <UserRound size={18} aria-hidden="true" />
            <span>User barcode</span>
            <strong>Check out</strong>
          </div>
          {bottle && (
            <button
              type="button"
              className="button button--secondary button--compact"
              onClick={resetCycle}
              disabled={isProcessing}
            >
              <RotateCcw size={15} />
              Cancel this scan
            </button>
          )}
        </div>
      </section>

      {feedback && (
        <div
          className={`scanner-feedback scanner-feedback--${feedback.tone}`}
          role={feedback.tone === 'error' ? 'alert' : 'status'}
        >
          {feedback.tone === 'success' ? (
            <CheckCircle2 size={21} aria-hidden="true" />
          ) : (
            <CircleAlert size={21} aria-hidden="true" />
          )}
          <div>
            <strong>{feedback.title}</strong>
            <span>{feedback.message}</span>
          </div>
        </div>
      )}
      {soundError && (
        <div className="notice notice--warning" role="alert">
          {soundError}
        </div>
      )}
    </div>
  )
}
