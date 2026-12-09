import { CheckCircle2, PackagePlus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useResource } from '../hooks/useResource'
import {
  bottleDraftToPayload,
  emptyBottleDraft,
  type BottleDraft,
} from '../utils/bottleDraft'
import { BottleFormFields } from './BottleFormFields'
import { ErrorState, LoadingState } from './States'

type AddBottlePanelProps = {
  cimsId: number
  onAdded: () => void
}

export function AddBottlePanel({
  cimsId,
  onAdded,
}: AddBottlePanelProps) {
  const [registrationId, setRegistrationId] = useState('')
  const [draft, setDraft] = useState<BottleDraft>(emptyBottleDraft)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [addedBottle, setAddedBottle] = useState<string | null>(null)
  const metadata = useResource(
    async () => {
      const [registrations, options, locationTypes, subLocations] =
        await Promise.all([
          api.compoundRegistrations(cimsId),
          api.bottleFilterOptions(),
          api.locationTypes(),
          api.allSubLocations(),
        ])
      return { registrations, options, locationTypes, subLocations }
    },
    [cimsId],
  )

  if (metadata.isLoading) {
    return <LoadingState label="Loading registration choices…" />
  }
  if (metadata.error) {
    return (
      <ErrorState error={metadata.error} onRetry={metadata.reload} />
    )
  }
  if (!metadata.data) return null

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setAddedBottle(null)
    try {
      if (!registrationId) {
        throw new Error('Select an annual inventory registration.')
      }
      const bottle = bottleDraftToPayload(draft)
      setIsSaving(true)
      const result = await api.addCompoundBottles(cimsId, {
        inventory_registration_id: Number(registrationId),
        bottles: [bottle],
      })
      setAddedBottle(result.bottle_ids[0])
      setDraft(emptyBottleDraft())
      metadata.reload()
      onAdded()
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : 'The bottle could not be registered.',
      )
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <section className="card operation-card operation-card--nested">
      <div className="card-section-heading">
        <div className="heading-with-icon">
          <PackagePlus size={20} />
          <div>
            <span className="eyebrow">Existing compound</span>
            <h2>Add a bottle to an annual registration</h2>
          </div>
        </div>
      </div>
      <form className="operation-form" onSubmit={submit}>
        <label className="field">
          <span>Inventory registration</span>
          <select
            value={registrationId}
            onChange={(event) => setRegistrationId(event.target.value)}
            required
          >
            <option value="">Select a registration</option>
            {metadata.data.registrations.map((registration) => (
              <option key={registration.id} value={registration.id}>
                {registration.source_year
                  ? `${registration.source_year} / ${registration.source_inventory_id}`
                  : `Manual registration ${registration.id}`}
                {registration.local_name
                  ? ` — ${registration.local_name}`
                  : ''}
                {` (${registration.bottle_count} bottles)`}
              </option>
            ))}
          </select>
        </label>
        <BottleFormFields
          draft={draft}
          onChange={setDraft}
          subLocations={metadata.data.subLocations}
          locationTypes={metadata.data.locationTypes}
          suppliers={metadata.data.options.suppliers}
          prefix={`compound-${cimsId}-bottle`}
        />
        {error && <div className="form-error">{error}</div>}
        {addedBottle && (
          <div className="operation-success">
            <CheckCircle2 size={18} />
            <span>
              Bottle registered.{' '}
              <Link to={`/bottles/${encodeURIComponent(addedBottle)}`}>
                Open {addedBottle}
              </Link>
            </span>
          </div>
        )}
        <div className="operation-actions">
          <button
            className="button button--primary"
            type="submit"
            disabled={isSaving || metadata.data.registrations.length === 0}
          >
            <PackagePlus size={16} />
            {isSaving ? 'Registering…' : 'Register bottle'}
          </button>
        </div>
      </form>
    </section>
  )
}
