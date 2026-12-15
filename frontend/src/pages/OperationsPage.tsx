import {
  Barcode,
  Boxes,
  CheckCircle2,
  FlaskConical,
  Plus,
  Trash2,
} from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { LocationType, StagedBottle } from '../api/types'
import { useAuth } from '../auth/context'
import { isAdminRole } from '../auth/roles'
import {
  bottleDraftToPayload,
  emptyBottleDraft,
  type BottleDraft,
} from '../utils/bottleDraft'
import { BottleFormFields } from '../components/BottleFormFields'
import { PageHeader } from '../components/PageHeader'
import { ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'

type CompoundDraft = {
  name: string
  name_prefix: string
  cas_number: string
  ec_number: string
  reach_number: string
  index_number: string
  molecular_weight: string
  internal_references: string
  department_id: string
  home_sub_location_id: string
  local_name: string
  comment_text: string
}

const emptyCompound = (): CompoundDraft => ({
  name: '',
  name_prefix: '',
  cas_number: '',
  ec_number: '',
  reach_number: '',
  index_number: '',
  molecular_weight: '',
  internal_references: '',
  department_id: '',
  home_sub_location_id: '',
  local_name: '',
  comment_text: '',
})

export function OperationsPage() {
  const { principal } = useAuth()
  const [compoundDraft, setCompoundDraft] = useState(emptyCompound)
  const [bottleDrafts, setBottleDrafts] = useState<BottleDraft[]>([
    emptyBottleDraft(),
  ])
  const [isSaving, setIsSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saved, setSaved] = useState<{
    cimsId: number
    bottleIds: string[]
  } | null>(null)

  const metadata = useResource(
    async () => {
      const [options, locationTypes, subLocations] = await Promise.all([
        api.bottleFilterOptions(),
        api.locationTypes(),
        api.allSubLocations(),
      ])
      return { options, locationTypes, subLocations }
    },
    [],
  )
  const staged = useResource(() => api.allStagedBottles(), [])

  if (!isAdminRole(principal?.role)) {
    return (
      <div className="page-stack">
        <PageHeader
          eyebrow="Inventory operations"
          title="Administrator access required"
          description="Inventory registration and state changes are restricted to CIMS administrators."
        />
        <div className="notice notice--warning">
          Sign in with an administrator API credential to use Phase 4
          workflows.
        </div>
      </div>
    )
  }
  if (metadata.isLoading) {
    return <LoadingState label="Loading inventory operations…" />
  }
  if (metadata.error) {
    return (
      <ErrorState error={metadata.error} onRetry={metadata.reload} />
    )
  }
  if (!metadata.data) return null
  const inventoryMetadata = metadata.data

  function updateCompound<Key extends keyof CompoundDraft>(
    key: Key,
    value: CompoundDraft[Key],
  ) {
    setCompoundDraft((current) => ({ ...current, [key]: value }))
  }

  function updateBottle(index: number, draft: BottleDraft) {
    setBottleDrafts((current) =>
      current.map((item, itemIndex) =>
        itemIndex === index ? draft : item,
      ),
    )
  }

  async function registerCompound(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaveError(null)
    setSaved(null)
    try {
      if (!compoundDraft.department_id) {
        throw new Error('Select a department for the registration.')
      }
      if (!compoundDraft.home_sub_location_id) {
        throw new Error('Select a home location.')
      }
      const bottles = bottleDrafts.map(bottleDraftToPayload)
      setIsSaving(true)
      const result = await api.registerCompound({
        name: compoundDraft.name.trim(),
        name_prefix: compoundDraft.name_prefix.trim() || undefined,
        cas_number: compoundDraft.cas_number.trim() || undefined,
        ec_number: compoundDraft.ec_number.trim() || undefined,
        reach_number: compoundDraft.reach_number.trim() || undefined,
        index_number: compoundDraft.index_number.trim() || undefined,
        molecular_weight:
          compoundDraft.molecular_weight.trim() || undefined,
        internal_references:
          compoundDraft.internal_references.trim() || undefined,
        registration: {
          department_id: Number(compoundDraft.department_id),
          home_sub_location_id: Number(
            compoundDraft.home_sub_location_id,
          ),
          local_name: compoundDraft.local_name.trim() || undefined,
          comment_text: compoundDraft.comment_text.trim() || undefined,
        },
        bottles,
      })
      setSaved({ cimsId: result.cims_id, bottleIds: result.bottle_ids })
      setBottleDrafts([emptyBottleDraft()])
    } catch (error) {
      setSaveError(
        error instanceof Error
          ? error.message
          : 'The compound could not be registered.',
      )
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="Phase 4"
        title="Inventory operations"
        description="Register compounds and bottles, or complete barcode-less rows that remained staged after import."
      />

      <section className="card operation-card">
        <div className="card-section-heading">
          <div className="heading-with-icon">
            <FlaskConical size={20} />
            <div>
              <span className="eyebrow">New catalogue item</span>
              <h2>Register compound and bottles</h2>
            </div>
          </div>
        </div>
        <form className="operation-form" onSubmit={registerCompound}>
          <div className="operation-form-grid">
            <label className="field field--span-2">
              <span>Compound name</span>
              <input
                value={compoundDraft.name}
                onChange={(event) =>
                  updateCompound('name', event.target.value)
                }
                required
              />
            </label>
            <label className="field">
              <span>Name prefix</span>
              <input
                value={compoundDraft.name_prefix}
                onChange={(event) =>
                  updateCompound('name_prefix', event.target.value)
                }
              />
            </label>
            <label className="field">
              <span>CAS number</span>
              <input
                value={compoundDraft.cas_number}
                onChange={(event) =>
                  updateCompound('cas_number', event.target.value)
                }
              />
            </label>
            <label className="field">
              <span>EC / EG number</span>
              <input
                value={compoundDraft.ec_number}
                onChange={(event) =>
                  updateCompound('ec_number', event.target.value)
                }
              />
            </label>
            <label className="field">
              <span>Molecular weight</span>
              <input
                type="number"
                min="0"
                step="any"
                value={compoundDraft.molecular_weight}
                onChange={(event) =>
                  updateCompound('molecular_weight', event.target.value)
                }
              />
            </label>
            <label className="field">
              <span>REACH number</span>
              <input
                value={compoundDraft.reach_number}
                onChange={(event) =>
                  updateCompound('reach_number', event.target.value)
                }
              />
            </label>
            <label className="field">
              <span>Index number</span>
              <input
                value={compoundDraft.index_number}
                onChange={(event) =>
                  updateCompound('index_number', event.target.value)
                }
              />
            </label>
            <label className="field field--span-2">
              <span>Internal references</span>
              <input
                value={compoundDraft.internal_references}
                onChange={(event) =>
                  updateCompound('internal_references', event.target.value)
                }
              />
            </label>
            <label className="field">
              <span>Department</span>
              <select
                value={compoundDraft.department_id}
                onChange={(event) =>
                  updateCompound('department_id', event.target.value)
                }
                required
              >
                <option value="">Select a department</option>
                {inventoryMetadata.options.departments.map((department) => (
                  <option key={department.id} value={department.id}>
                    {department.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Home location</span>
              <select
                value={compoundDraft.home_sub_location_id}
                onChange={(event) =>
                  updateCompound(
                    'home_sub_location_id',
                    event.target.value,
                  )
                }
                required
              >
                <option value="">Select a home location</option>
                {inventoryMetadata.subLocations
                  .filter((item) => item.kind !== 'USER')
                  .map((subLocation) => (
                    <option key={subLocation.id} value={subLocation.id}>
                      {subLocation.name}
                    </option>
                  ))}
              </select>
            </label>
            <label className="field">
              <span>Local registration name</span>
              <input
                value={compoundDraft.local_name}
                onChange={(event) =>
                  updateCompound('local_name', event.target.value)
                }
              />
            </label>
            <label className="field field--span-2">
              <span>Registration comment</span>
              <textarea
                rows={2}
                value={compoundDraft.comment_text}
                onChange={(event) =>
                  updateCompound('comment_text', event.target.value)
                }
              />
            </label>
          </div>

          <div className="operation-divider">
            <span>Bottles in this registration</span>
            <button
              className="button button--quiet button--small"
              type="button"
              onClick={() =>
                setBottleDrafts((current) => [
                  ...current,
                  emptyBottleDraft(),
                ])
              }
            >
              <Plus size={15} />
              Add another bottle
            </button>
          </div>

          <div className="operation-bottle-list">
            {bottleDrafts.map((draft, index) => (
              <fieldset className="bottle-entry" key={index}>
                <legend>Bottle {index + 1}</legend>
                {bottleDrafts.length > 1 && (
                  <button
                    className="icon-button bottle-entry__remove"
                    type="button"
                    aria-label={`Remove bottle ${index + 1}`}
                    onClick={() =>
                      setBottleDrafts((current) =>
                        current.filter(
                          (_, itemIndex) => itemIndex !== index,
                        ),
                      )
                    }
                  >
                    <Trash2 size={15} />
                  </button>
                )}
                <BottleFormFields
                  draft={draft}
                  onChange={(next) => updateBottle(index, next)}
                  subLocations={inventoryMetadata.subLocations}
                  locationTypes={inventoryMetadata.locationTypes}
                  suppliers={inventoryMetadata.options.suppliers}
                  prefix={`new-bottle-${index}`}
                />
              </fieldset>
            ))}
          </div>

          {saveError && <div className="form-error">{saveError}</div>}
          {saved && (
            <div className="operation-success">
              <CheckCircle2 size={18} />
              <span>
                Registered {saved.bottleIds.join(', ')}.{' '}
                <Link to={`/compounds/${saved.cimsId}`}>
                  Open CIMS {saved.cimsId}
                </Link>
                {' · '}
                <Link to={`/structure-editor?cimsId=${saved.cimsId}`}>
                  Draw its structure
                </Link>
              </span>
            </div>
          )}
          <div className="operation-actions">
            <button
              className="button button--primary"
              type="submit"
              disabled={isSaving}
            >
              <Boxes size={16} />
              {isSaving ? 'Registering…' : 'Register inventory'}
            </button>
          </div>
        </form>
      </section>

      <section className="card operation-card">
        <div className="card-section-heading">
          <div className="heading-with-icon">
            <Barcode size={20} />
            <div>
              <span className="eyebrow">Staged source rows</span>
              <h2>Complete missing barcodes</h2>
            </div>
          </div>
          <span className="metric-inline">
            {staged.data?.length.toLocaleString() ?? '—'} pending
          </span>
        </div>
        {staged.isLoading ? (
          <LoadingState label="Loading staged bottles…" />
        ) : staged.error ? (
          <ErrorState error={staged.error} onRetry={staged.reload} />
        ) : staged.data?.length ? (
          <div className="staged-list">
            {staged.data.map((row) => (
              <StagedBottleCompletion
                key={row.id}
                row={row}
                locationTypes={inventoryMetadata.locationTypes}
                onCompleted={staged.reload}
              />
            ))}
          </div>
        ) : (
          <div className="operation-empty">
            All staged bottle rows have been materialized.
          </div>
        )}
      </section>
    </div>
  )
}

type StagedBottleCompletionProps = {
  row: StagedBottle
  locationTypes: LocationType[]
  onCompleted: () => void
}

function StagedBottleCompletion({
  row,
  locationTypes,
  onCompleted,
}: StagedBottleCompletionProps) {
  const [barcode, setBarcode] = useState('')
  const [locationType, setLocationType] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [completedBottle, setCompletedBottle] = useState<string | null>(
    null,
  )

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setIsSaving(true)
    try {
      const result = await api.completeStagedBottle(
        row.id,
        barcode,
        locationType || undefined,
      )
      setCompletedBottle(result.bottle.bottle_id)
      onCompleted()
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : 'The staged row could not be completed.',
      )
    } finally {
      setIsSaving(false)
    }
  }

  const raw = row.raw_row
  const destination = [raw.Room, raw.Storage]
    .filter((value) => typeof value === 'string' && value)
    .join(' · ')
  const quantity = [raw.amount, raw.unit]
    .filter((value) => typeof value === 'string' && value)
    .join(' ')

  if (completedBottle) {
    return (
      <div className="staged-row operation-success">
        <CheckCircle2 size={18} />
        <span>
          Staged row {row.source_row_number} was materialized as{' '}
          <Link to={`/bottles/${encodeURIComponent(completedBottle)}`}>
            {completedBottle}
          </Link>
          .
        </span>
      </div>
    )
  }

  return (
    <div className="staged-row">
      <div className="staged-row__summary">
        <div>
          <strong>{row.compound_name || `CIMS ${row.cims_id ?? '—'}`}</strong>
          <span>
            Source row {row.source_row_number} · transaction{' '}
            {row.source_transaction_id ?? '—'}
          </span>
        </div>
        <dl>
          <div>
            <dt>Candidate</dt>
            <dd className="mono">
              {row.candidate_bottle_id || 'No candidate ID'}
            </dd>
          </div>
          <div>
            <dt>Location</dt>
            <dd>{destination || 'Not supplied'}</dd>
          </div>
          <div>
            <dt>Quantity</dt>
            <dd>{quantity || 'Not supplied'}</dd>
          </div>
        </dl>
      </div>
      <form className="staged-row__form" onSubmit={submit}>
        <label className="field">
          <span>Scanned barcode</span>
          <input
            value={barcode}
            onChange={(event) => setBarcode(event.target.value)}
            maxLength={6}
            title="Bottle barcodes can contain at most 6 characters"
            required
          />
        </label>
        <label className="field">
          <span>Location type override</span>
          <select
            value={locationType}
            onChange={(event) => setLocationType(event.target.value)}
          >
            <option value="">Use source / location</option>
            {locationTypes.map((type) => (
              <option key={type.code} value={type.code}>
                {type.display_name}
              </option>
            ))}
          </select>
        </label>
        <button
          className="button button--primary"
          type="submit"
          disabled={isSaving}
        >
          <Barcode size={16} />
          {isSaving ? 'Completing…' : 'Materialize bottle'}
        </button>
      </form>
      {error && <div className="form-error">{error}</div>}
    </div>
  )
}
