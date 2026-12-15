import { ArrowLeft, CheckCircle2, CopyPlus } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type {
  Bottle,
  BottleFilterOptions,
  BottleMutation,
  LocationType,
  SubLocation,
  User,
} from '../api/types'
import { useAuth } from '../auth/context'
import { isAdminRole } from '../auth/roles'
import { BottleFormFields } from '../components/BottleFormFields'
import { PageHeader } from '../components/PageHeader'
import { ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'
import {
  bottleDraftToCloneOverrides,
  type BottleDraft,
} from '../utils/bottleDraft'

type CreateBottleMetadata = {
  bottle: Bottle
  newBottleId: string
  users: User[]
  options: BottleFilterOptions
  locationTypes: LocationType[]
  subLocations: SubLocation[]
}

function bottleToDraft(
  bottle: Bottle,
  newBottleId: string,
): BottleDraft {
  return {
    bottle_id: newBottleId,
    sub_location_id: String(bottle.sub_location_id),
    location_type: bottle.location_type ?? '',
    quantity_value: bottle.quantity_value ?? '',
    quantity_unit: bottle.quantity_unit ?? '',
    item_count:
      bottle.item_count === null ? '' : String(bottle.item_count),
    supplier_id:
      bottle.supplier_id === null ? '' : String(bottle.supplier_id),
    purchaser_reference: bottle.purchaser_reference ?? '',
    article_number: bottle.article_number ?? '',
    concentration: bottle.concentration ?? '',
    package_size: bottle.package_size ?? '',
    package_unit: bottle.package_unit ?? '',
    quality: bottle.quality ?? '',
    batch_number: bottle.batch_number ?? '',
    expiry_date: bottle.expiry_date ?? '',
    free_text: bottle.free_text ?? '',
    import_country: bottle.import_country ?? '',
  }
}

function CreateBottleForm({
  metadata,
}: {
  metadata: CreateBottleMetadata
}) {
  const {
    bottle,
    newBottleId,
    users,
    options,
    locationTypes,
    subLocations,
  } = metadata
  const [draft, setDraft] = useState<BottleDraft>(() =>
    bottleToDraft(bottle, newBottleId),
  )
  const [registeredBy, setRegisteredBy] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [created, setCreated] = useState<BottleMutation | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!registeredBy) {
      setError('Select who is registering the new bottle.')
      return
    }
    setError(null)
    setIsSaving(true)
    try {
      const overrides = bottleDraftToCloneOverrides(draft)
      setCreated(
        await api.cloneBottle(
          bottle.bottle_id,
          registeredBy,
          overrides,
        ),
      )
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : 'The bottle could not be created.',
      )
    } finally {
      setIsSaving(false)
    }
  }

  let outcome: ReactNode = null
  if (created) {
    outcome = (
      <div className="operation-success">
        <CheckCircle2 size={18} />
        <span>
          Bottle created.{' '}
          <Link
            to={`/bottles/${encodeURIComponent(created.bottle.bottle_id)}`}
          >
            Open {created.bottle.bottle_id}
          </Link>
        </span>
      </div>
    )
  }

  return (
    <div className="page-stack">
      <Link
        className="back-link"
        to={`/bottles/${encodeURIComponent(bottle.bottle_id)}`}
      >
        <ArrowLeft size={16} />
        Back to bottle {bottle.bottle_id}
      </Link>
      <PageHeader
        eyebrow={`Copy from bottle ${bottle.bottle_id}`}
        title="Create new bottle"
        description="Review and edit the copied details, select who registers the bottle, and confirm creation."
      />

      <section className="card operation-card">
        <div className="card-section-heading">
          <div className="heading-with-icon">
            <CopyPlus size={20} />
            <div>
              <span className="eyebrow">Prefilled bottle</span>
              <h2>Details copied from {bottle.bottle_id}</h2>
            </div>
          </div>
        </div>
        <form className="operation-form" onSubmit={submit}>
          <div className="copy-bottle-context">
            <div>
              <span>Compound</span>
              <strong>{bottle.compound_name}</strong>
            </div>
            <div>
              <span>CIMS ID</span>
              <strong className="mono">{bottle.cims_id}</strong>
            </div>
            <div>
              <span>Inventory registration</span>
              <strong>
                {bottle.registration_local_name ||
                  `Registration ${bottle.inventory_registration_id}`}
              </strong>
            </div>
          </div>
          <label className="field">
            <span>New bottle ID</span>
            <input
              className="mono new-bottle-id-input"
              value={newBottleId}
              aria-label="New bottle ID"
              aria-describedby="new-bottle-id-note"
              readOnly
            />
            <small id="new-bottle-id-note" className="field-help">
              Generated by CIMS. Final availability is checked when the
              bottle is created.
            </small>
          </label>
          <BottleFormFields
            draft={draft}
            onChange={setDraft}
            subLocations={subLocations}
            locationTypes={locationTypes}
            suppliers={options.suppliers}
            prefix="copy-bottle"
            showBarcode={false}
            showLocation={false}
            requireLocationType={false}
            disabled={isSaving || Boolean(created)}
          />
          <label className="field">
            <span>Registered by</span>
            <select
              aria-label="Registered by"
              value={registeredBy}
              onChange={(event) => setRegisteredBy(event.target.value)}
              required
              disabled={!users.length || isSaving || Boolean(created)}
            >
              <option value="">
                {users.length
                  ? 'Select a user'
                  : 'No active users available'}
              </option>
              {users.map((user) => (
                <option key={user.user_code} value={user.user_code}>
                  {user.display_name} ({user.user_code})
                </option>
              ))}
            </select>
            <small className="field-help">
              The new bottle is initially checked out to this user's
              personal CIMS location.
            </small>
          </label>
          {error && <div className="form-error">{error}</div>}
          {outcome}
          <div className="operation-actions">
            <button
              className="button button--primary"
              type="submit"
              disabled={
                isSaving ||
                !users.length ||
                Boolean(created)
              }
            >
              <CopyPlus size={16} />
              {isSaving ? 'Creating…' : 'Create new bottle'}
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}

export function CreateBottlePage() {
  const bottleId = decodeURIComponent(
    useParams<{ bottleId: string }>().bottleId ?? '',
  )
  const { principal } = useAuth()
  const isAdmin = isAdminRole(principal?.role)
  const metadata = useResource<CreateBottleMetadata | null>(
    async () => {
      if (!isAdmin || !bottleId) return null
      const [
        bottle,
        preview,
        users,
        options,
        locationTypes,
        subLocations,
      ] = await Promise.all([
        api.bottle(bottleId),
        api.previewBottleClone(bottleId),
        api.allUsers(),
        api.bottleFilterOptions(),
        api.locationTypes(),
        api.allSubLocations(),
      ])
      return {
        bottle,
        newBottleId: preview.new_bottle_id,
        users,
        options,
        locationTypes,
        subLocations,
      }
    },
    [bottleId, isAdmin],
  )

  if (!isAdmin) {
    return (
      <ErrorState
        error={new Error('Administrator role required to create bottles.')}
      />
    )
  }
  if (!bottleId) {
    return <ErrorState error={new Error('The bottle ID is missing.')} />
  }
  if (metadata.isLoading) {
    return <LoadingState label="Loading bottle details…" />
  }
  if (metadata.error) {
    return (
      <ErrorState error={metadata.error} onRetry={metadata.reload} />
    )
  }
  if (!metadata.data) return null

  return (
    <CreateBottleForm
      key={`${metadata.data.bottle.bottle_id}-${metadata.data.newBottleId}`}
      metadata={metadata.data}
    />
  )
}
