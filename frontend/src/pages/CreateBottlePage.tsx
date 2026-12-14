import { ArrowLeft, CheckCircle2, CopyPlus } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Bottle, BottleMutation } from '../api/types'
import { useAuth } from '../auth/context'
import { PageHeader } from '../components/PageHeader'
import { ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'
import { formatDate } from '../utils/format'

function CopiedField({
  label,
  value,
  wide = false,
  multiline = false,
}: {
  label: string
  value: string | number | null
  wide?: boolean
  multiline?: boolean
}) {
  const displayValue =
    value === null || value === '' ? '—' : String(value)
  return (
    <label className={`field ${wide ? 'field--span-3' : ''}`}>
      <span>{label}</span>
      {multiline ? (
        <textarea value={displayValue} readOnly rows={3} />
      ) : (
        <input value={displayValue} readOnly />
      )}
    </label>
  )
}

function BottleFields({ bottle }: { bottle: Bottle }) {
  return (
    <div className="operation-form-grid">
      <CopiedField label="Source bottle ID" value={bottle.bottle_id} />
      <CopiedField label="Compound" value={bottle.compound_name} />
      <CopiedField label="CIMS ID" value={bottle.cims_id} />
      <CopiedField
        label="Inventory registration"
        value={bottle.inventory_registration_id}
      />
      <CopiedField
        label="Registration name"
        value={bottle.registration_local_name}
      />
      <CopiedField label="Destination" value={bottle.sub_location_name} />
      <CopiedField
        label="Location type"
        value={bottle.location_type}
      />
      <CopiedField label="Quantity" value={bottle.quantity_value} />
      <CopiedField label="Unit" value={bottle.quantity_unit} />
      <CopiedField
        label="Normalized quantity"
        value={bottle.normalized_quantity_value}
      />
      <CopiedField
        label="Normalized unit"
        value={bottle.normalized_quantity_unit}
      />
      <CopiedField label="Item count" value={bottle.item_count} />
      <CopiedField label="Supplier" value={bottle.supplier_name} />
      <CopiedField
        label="Purchaser reference"
        value={bottle.purchaser_reference}
      />
      <CopiedField
        label="Article number"
        value={bottle.article_number}
      />
      <CopiedField label="Concentration" value={bottle.concentration} />
      <CopiedField label="Package size" value={bottle.package_size} />
      <CopiedField label="Package unit" value={bottle.package_unit} />
      <CopiedField label="Quality" value={bottle.quality} />
      <CopiedField label="Batch number" value={bottle.batch_number} />
      <CopiedField
        label="Expiry date"
        value={bottle.expiry_date ? formatDate(bottle.expiry_date) : null}
      />
      <CopiedField
        label="Original expiry value"
        value={bottle.expiry_raw}
      />
      <CopiedField
        label="Import country"
        value={bottle.import_country}
      />
      <CopiedField
        label="Notes"
        value={bottle.free_text}
        wide
        multiline
      />
    </div>
  )
}

export function CreateBottlePage() {
  const bottleId = decodeURIComponent(
    useParams<{ bottleId: string }>().bottleId ?? '',
  )
  const { principal } = useAuth()
  const isAdmin = principal?.role === 'ADMIN'
  const metadata = useResource<{
    bottle: Bottle
    newBottleId: string
    users: Awaited<ReturnType<typeof api.allUsers>>
  } | null>(
    async () => {
      if (!isAdmin || !bottleId) return null
      const [bottle, preview, users] = await Promise.all([
        api.bottle(bottleId),
        api.previewBottleClone(bottleId),
        api.allUsers(),
      ])
      return {
        bottle,
        newBottleId: preview.new_bottle_id,
        users,
      }
    },
    [bottleId, isAdmin],
  )
  const [registeredBy, setRegisteredBy] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [created, setCreated] = useState<BottleMutation | null>(null)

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
  const { bottle, newBottleId, users } = metadata.data

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!registeredBy) {
      setError('Select who is registering the new bottle.')
      return
    }
    setError(null)
    setIsSaving(true)
    try {
      setCreated(
        await api.cloneBottle(
          bottle.bottle_id,
          newBottleId,
          registeredBy,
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
        description="Review the copied details, select who registers the bottle, and confirm creation."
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
          <div className="notice notice--info">
            <strong>New bottle ID</strong>
            <code className="new-bottle-id">{newBottleId}</code>
          </div>
          <label className="field">
            <span>New bottle ID</span>
            <input
              className="mono new-bottle-id-input"
              value={newBottleId}
              readOnly
              aria-label="New bottle ID"
              aria-describedby="new-bottle-id-note"
            />
            <small id="new-bottle-id-note" className="field-help">
              This ID is checked again when the bottle is created.
            </small>
          </label>
          <BottleFields bottle={bottle} />
          <label className="field">
            <span>Registered by</span>
            <select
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
