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
import { ApiError, api } from '../api/client'
import type { SubLocation } from '../api/types'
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
  const [destination, setDestination] = useState<SubLocation | null>(
    null,
  )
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
  }, [destination, isAdmin, isProcessing])

  function signal(sound: ScannerSound): void {
    void playScannerSound(sound).catch(() => {
      setSoundError(
        sound === 'success'
          ? 'The transaction succeeded, but the success sound could not be played.'
          : 'The transaction failed, but the failure sound could not be played.',
      )
    })
  }

  function changeLocation(): void {
    setDestination(null)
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
      if (!destination) {
        const scannedDestination =
          await api.subLocationByScannerLabel(scannedBarcode)
        setDestination(scannedDestination)
        return
      }

      let nextDestination: SubLocation | null = null
      try {
        nextDestination =
          await api.subLocationByScannerLabel(scannedBarcode)
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 404) throw error
      }
      if (nextDestination) {
        setDestination(nextDestination)
        return
      }

      const bottle = await api.bottle(scannedBarcode)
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

  const awaitingBottle = destination !== null

  return (
    <div className="page-stack scanner-page">
      <PageHeader
        eyebrow="Store-room workflow"
        title="Check-in / Check-out"
        description="Scan a box or user location, then scan bottles or another location at any time."
      />

      <section
        className={`scanner-card ${
          awaitingBottle
            ? 'scanner-card--awaiting-bottle'
            : 'scanner-card--awaiting-location'
        }`}
      >
        <div className="scanner-stage-heading" aria-live="polite">
          <div className="scanner-stage-heading__icon">
            {awaitingBottle ? (
              <ArrowRightLeft size={31} aria-hidden="true" />
            ) : (
              <ScanLine size={31} aria-hidden="true" />
            )}
          </div>
          <div>
            <span className="scanner-stage-heading__step">
              Step {awaitingBottle ? '2' : '1'} of 2
            </span>
            <h2>
              {awaitingBottle
                ? 'Scan bottle or location'
                : 'Scan location'}
            </h2>
            <p>
              {destination
                ? `Move bottles to ${destination.name}, or scan a new location.`
                : 'Use a box barcode to check in, or a user barcode to check out.'}
            </p>
          </div>
        </div>

        {destination && (
          <div className="scanner-location">
            <div className="scanner-location__identity">
              {destination.kind === 'USER' ? (
                <UserRound size={22} aria-hidden="true" />
              ) : (
                <Boxes size={22} aria-hidden="true" />
              )}
              <div>
                <span>Location barcode</span>
                <strong className="mono">
                  {destination.scanner_label ?? destination.barcode ?? '—'}
                </strong>
              </div>
            </div>
            <div className="scanner-location__detail">
              <span>Location</span>
              <strong>{destination.name}</strong>
            </div>
            <div className="scanner-location__detail">
              <span>Kind</span>
              <strong>
                {destination.kind === 'USER'
                  ? 'Check-out user'
                  : 'Check-in box'}
              </strong>
            </div>
            <div className="scanner-location__detail">
              <span>Accepted types</span>
              <strong>
                {destination.kind === 'USER'
                  ? 'Any'
                  : destination.accepted_location_types.join(', ') ||
                    'None'}
              </strong>
            </div>
          </div>
        )}

        <form className="scanner-form" onSubmit={submitScan}>
          <label htmlFor="scanner-barcode">
            {awaitingBottle
              ? 'Bottle or location barcode'
              : 'Location barcode'}
          </label>
          <div className="scanner-input">
            <Barcode size={25} aria-hidden="true" />
            <input
              ref={inputRef}
              id="scanner-barcode"
              value={scan}
              onChange={(event) => setScan(event.target.value)}
              placeholder={
                awaitingBottle
                  ? 'Scan bottle or a new location'
                  : 'Scan box or user barcode'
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
                : awaitingBottle
                  ? 'Use scan'
                  : 'Use location'}
            </button>
          </div>
          <p id="scanner-hint" className="scanner-hint">
            Leave this field focused while working with the wireless
            scanner.{' '}
            {destination
              ? 'The selected location stays active. Scan bottles to use it, or scan another location to switch.'
              : 'The next scan selects the location for the batch.'}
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
          {destination && (
            <button
              type="button"
              className="button button--secondary button--compact"
              onClick={changeLocation}
              disabled={isProcessing}
            >
              <RotateCcw size={15} />
              Change location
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
