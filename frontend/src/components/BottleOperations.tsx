import {
  ArrowRightLeft,
  Boxes,
  CheckCircle2,
  PackagePlus,
  RotateCcw,
  Tag,
  Trash2,
} from 'lucide-react'
import { useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { Bottle, BottleMutation } from '../api/types'
import { useAuth } from '../auth/context'
import { isAdminRole } from '../auth/roles'
import { useResource } from '../hooks/useResource'
import { ErrorState, LoadingState } from './States'

type BottleOperationsProps = {
  bottle: Bottle
  onChanged: (mutation?: BottleMutation) => void
}

export function BottleOperations({
  bottle,
  onChanged,
}: BottleOperationsProps) {
  const { principal } = useAuth()
  const isAdmin = isAdminRole(principal?.role)
  const metadata = useResource(
    async () => {
      const [destinations, locationTypes, users] = await Promise.all([
        api.allSubLocations({ bottle_id: bottle.bottle_id }),
        api.locationTypes(),
        isAdmin ? api.allUsers() : Promise.resolve([]),
      ])
      return { destinations, locationTypes, users }
    },
    [bottle.bottle_id, bottle.location_type, isAdmin],
  )
  const [destinationId, setDestinationId] = useState('')
  const [moveLocationType, setMoveLocationType] = useState('')
  const [quantity, setQuantity] = useState(bottle.quantity_value ?? '')
  const [quantityUnit, setQuantityUnit] = useState(
    bottle.quantity_unit ?? '',
  )
  const [quantityReason, setQuantityReason] = useState('')
  const [classification, setClassification] = useState('')
  const [classificationReason, setClassificationReason] = useState('')
  const [stateReason, setStateReason] = useState('')
  const [actorUserCode, setActorUserCode] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  const selectedDestination = useMemo(
    () =>
      metadata.data?.destinations.find(
        (item) => item.id === Number(destinationId),
      ),
    [metadata.data, destinationId],
  )
  const currentDestination = useMemo(
    () =>
      metadata.data?.destinations.find(
        (item) => item.id === bottle.sub_location_id,
      ),
    [metadata.data, bottle.sub_location_id],
  )
  const moveTypeChoices =
    selectedDestination?.kind === 'USER'
      ? []
      : selectedDestination?.accepted_location_types ?? []
  const needsMoveType =
    !bottle.location_type &&
    selectedDestination?.kind !== 'USER' &&
    moveTypeChoices.length !== 1
  const compatibleClassificationChoices =
    currentDestination?.kind === 'USER'
      ? (metadata.data?.locationTypes ?? [])
      : (metadata.data?.locationTypes ?? []).filter((type) =>
          currentDestination?.accepted_location_types.includes(type.code),
        )
  const classificationChoices = compatibleClassificationChoices.filter(
    (type) => type.code !== bottle.location_type,
  )
  const reclassificationHint =
    currentDestination?.kind === 'USER'
      ? 'There is no other active location type to assign.'
      : bottle.location_type
        ? `This location only accepts ${
            metadata.data?.locationTypes.find(
              (type) => type.code === bottle.location_type,
            )?.display_name ?? bottle.location_type
          }. Check the bottle out to a person to reclassify it: a checked-out bottle can be given any type, and it can then only be checked in at a location that accepts the new type.`
        : 'This location accepts no known type.'

  if (!isAdmin) return null
  if (metadata.isLoading) {
    return <LoadingState label="Loading inventory operations…" />
  }
  if (metadata.error) {
    return (
      <ErrorState error={metadata.error} onRetry={metadata.reload} />
    )
  }
  if (!metadata.data) return null

  function begin(): void {
    setError(null)
    setSuccess(null)
    setIsSaving(true)
  }

  function finish(message: string, mutation?: BottleMutation): void {
    setSuccess(message)
    setError(null)
    metadata.reload()
    onChanged(mutation)
  }

  function fail(caught: unknown, fallback: string): void {
    setError(caught instanceof Error ? caught.message : fallback)
    setSuccess(null)
  }

  async function submitMove(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedDestination) {
      setError('Select a location.')
      return
    }
    if (needsMoveType && !moveLocationType) {
      setError(
        'Select the explicit location type for this physical location.',
      )
      return
    }
    begin()
    try {
      if (selectedDestination.kind === 'USER') {
        await api.checkoutBottle(
          bottle.bottle_id,
          selectedDestination.id,
        )
      } else if (bottle.sub_location_kind === 'USER') {
        await api.checkinBottle(
          bottle.bottle_id,
          selectedDestination.id,
          moveLocationType || undefined,
        )
      } else {
        await api.moveBottle(bottle.bottle_id, {
          destination_id: selectedDestination.id,
          requested_location_type: moveLocationType || undefined,
        })
      }
      finish(
        selectedDestination.kind === 'USER'
          ? 'Bottle checked out.'
          : bottle.sub_location_kind === 'USER'
            ? 'Bottle checked in.'
            : 'Bottle moved.',
      )
      setDestinationId('')
      setMoveLocationType('')
    } catch (caught) {
      fail(caught, 'The bottle could not be moved.')
    } finally {
      setIsSaving(false)
    }
  }

  async function submitQuantity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!quantity.trim() || !quantityReason.trim()) {
      setError('Enter a quantity and mandatory reason.')
      return
    }
    begin()
    try {
      const result = await api.adjustBottleQuantity(
        bottle.bottle_id,
        quantity,
        quantityUnit || undefined,
        quantityReason,
      )
      setQuantity(result.bottle.quantity_value ?? '')
      setQuantityUnit(result.bottle.quantity_unit ?? '')
      setQuantityReason('')
      finish('Quantity adjusted and audited.', result)
    } catch (caught) {
      fail(caught, 'The quantity could not be adjusted.')
    } finally {
      setIsSaving(false)
    }
  }

  async function submitClassification(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!classification || !classificationReason.trim()) {
      setError('Select a location type and provide a reason.')
      return
    }
    begin()
    try {
      const result = await api.changeBottleLocationType(
        bottle.bottle_id,
        classification,
        classificationReason,
      )
      setClassification('')
      setClassificationReason('')
      finish('Location type changed with an audit event.', result)
    } catch (caught) {
      fail(caught, 'The location type could not be changed.')
    } finally {
      setIsSaving(false)
    }
  }

  async function submitState(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!stateReason.trim()) {
      setError('A mandatory reason is required.')
      return
    }
    if (bottle.status !== 'DISCARDED' && !actorUserCode) {
      setError('Select the user who discarded the bottle.')
      return
    }
    begin()
    try {
      if (bottle.status === 'DISCARDED') {
        const result = await api.restoreBottle(
          bottle.bottle_id,
          stateReason,
        )
        finish('Bottle restored.', result)
      } else {
        const result = await api.discardBottle(
          bottle.bottle_id,
          stateReason,
          actorUserCode,
        )
        finish('Bottle discarded; the record was retained.', result)
      }
      setStateReason('')
      setActorUserCode('')
    } catch (caught) {
      fail(caught, 'The bottle state could not be changed.')
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <section className="card operation-card bottle-operations">
      <div className="card-section-heading">
        <div>
          <span className="eyebrow">Authenticated changes</span>
          <h2>Inventory operations</h2>
        </div>
        <span className="metric-inline">{principal?.user_code}</span>
      </div>
      {success && (
        <div className="operation-success">
          <CheckCircle2 size={18} />
          <span>{success}</span>
        </div>
      )}
      {error && <div className="form-error">{error}</div>}

      <div className="bottle-operation-grid">
        <form className="operation-panel" onSubmit={submitMove}>
          <div className="operation-panel__heading">
            <ArrowRightLeft size={18} />
            <h3>Move / check-out / check-in</h3>
          </div>
          <label className="field">
            <span>Location</span>
            <select
              value={destinationId}
              onChange={(event) => {
                setDestinationId(event.target.value)
                setMoveLocationType('')
              }}
              required
            >
              <option value="">Select a location</option>
              {metadata.data.destinations
                .filter(
                  (destination) =>
                    destination.id !== bottle.sub_location_id,
                )
                .map((destination) => (
                  <option key={destination.id} value={destination.id}>
                    {destination.name}
                    {destination.scanner_label
                      ? ` — ${destination.scanner_label}`
                      : ''}
                  </option>
                ))}
            </select>
          </label>
          {needsMoveType && (
            <label className="field">
              <span>Explicit classification</span>
              <select
                value={moveLocationType}
                onChange={(event) =>
                  setMoveLocationType(event.target.value)
                }
                required
                disabled={moveTypeChoices.length === 0}
              >
                <option value="">
                  {moveTypeChoices.length
                    ? 'Select a location type'
                    : 'Location accepts no known type'}
                </option>
                {moveTypeChoices.map((code) => {
                  const type = metadata.data?.locationTypes.find(
                    (item) => item.code === code,
                  )
                  return (
                    <option key={code} value={code}>
                      {type?.display_name ?? code}
                    </option>
                  )
                })}
              </select>
            </label>
          )}
          <p className="operation-panel__note">
            Checkout keeps an unclassified bottle NULL; check-in or a physical
            move validates the location type again on the server.
          </p>
          <button
            className="button button--primary button--wide"
            type="submit"
            disabled={isSaving || (needsMoveType && !moveTypeChoices.length)}
          >
            Save placement
          </button>
        </form>

        <form className="operation-panel" onSubmit={submitQuantity}>
          <div className="operation-panel__heading">
            <Boxes size={18} />
            <h3>Adjust quantity</h3>
          </div>
          <div className="paired-fields">
            <label className="field">
              <span>Quantity</span>
              <input
                type="number"
                min="0"
                step="any"
                value={quantity}
                onChange={(event) => setQuantity(event.target.value)}
                required
              />
            </label>
            <label className="field">
              <span>Unit</span>
              <input
                value={quantityUnit}
                onChange={(event) => setQuantityUnit(event.target.value)}
                required
              />
            </label>
          </div>
          <label className="field">
            <span>Mandatory reason</span>
            <textarea
              rows={3}
              value={quantityReason}
              onChange={(event) => setQuantityReason(event.target.value)}
              required
            />
          </label>
          <button
            className="button button--primary button--wide"
            type="submit"
            disabled={isSaving}
          >
            Adjust quantity
          </button>
        </form>

        <form
          className="operation-panel"
          onSubmit={submitClassification}
        >
          <div className="operation-panel__heading">
            <Tag size={18} />
            <h3>Change location type</h3>
          </div>
          {classificationChoices.length ? (
            <label className="field">
              <span>New type</span>
              <select
                value={classification}
                onChange={(event) => setClassification(event.target.value)}
                required
              >
                <option value="">Select a compatible type</option>
                {classificationChoices.map((type) => (
                  <option key={type.code} value={type.code}>
                    {type.display_name}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <p className="operation-panel__note">
              {reclassificationHint}
            </p>
          )}
          <label className="field">
            <span>Mandatory reason</span>
            <textarea
              rows={3}
              value={classificationReason}
              onChange={(event) =>
                setClassificationReason(event.target.value)
              }
              required
            />
          </label>
          <p className="operation-panel__note">
            This does not move the bottle. Ordinary moves preserve a populated
            location type.
          </p>
          <button
            className="button button--primary button--wide"
            type="submit"
            disabled={isSaving || !classificationChoices.length}
          >
            Change type
          </button>
        </form>

        <div className="operation-panel">
          <div className="operation-panel__heading">
            <PackagePlus size={18} />
            <h3>Create new bottle</h3>
          </div>
          <p className="operation-panel__note">
            Review a new bottle form prefilled with this bottle's details,
            select who registers it, and confirm creation.
          </p>
          <Link
            className="button button--primary button--wide"
            to={`/bottles/${encodeURIComponent(bottle.bottle_id)}/create`}
          >
            <PackagePlus size={16} />
            Create new bottle
          </Link>
        </div>

        <form className="operation-panel" onSubmit={submitState}>
          <div className="operation-panel__heading">
            {bottle.status === 'DISCARDED' ? (
              <RotateCcw size={18} />
            ) : (
              <Trash2 size={18} />
            )}
            <h3>
              {bottle.status === 'DISCARDED'
                ? 'Restore bottle'
                : 'Discard bottle'}
            </h3>
          </div>
          {bottle.status !== 'DISCARDED' && (
            <label className="field">
              <span>Discarded by</span>
              <select
                value={actorUserCode}
                onChange={(event) => setActorUserCode(event.target.value)}
                required
                disabled={!metadata.data.users.length}
              >
                <option value="">
                  {metadata.data.users.length
                    ? 'Select a user'
                    : 'No active users available'}
                </option>
                {metadata.data.users.map((user) => (
                  <option key={user.user_code} value={user.user_code}>
                    {user.display_name} ({user.user_code})
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="field">
            <span>Mandatory reason</span>
            <textarea
              rows={3}
              value={stateReason}
              onChange={(event) => setStateReason(event.target.value)}
              required
            />
          </label>
          <p className="operation-panel__note">
            The bottle record and event history remain in CIMS.
          </p>
          <button
            className={`button button--wide ${
              bottle.status === 'DISCARDED'
                ? 'button--secondary'
                : 'button--danger'
            }`}
            type="submit"
            disabled={isSaving}
          >
            {bottle.status === 'DISCARDED'
              ? 'Restore bottle'
              : 'Discard bottle'}
          </button>
        </form>
      </div>
    </section>
  )
}
