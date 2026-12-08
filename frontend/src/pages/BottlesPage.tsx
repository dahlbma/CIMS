import { Filter, RotateCcw, Search, SlidersHorizontal } from 'lucide-react'
import { useMemo, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { BottleFilters, BottleStatus } from '../api/types'
import { BottleTable } from '../components/BottleTable'
import { PageHeader } from '../components/PageHeader'
import { Pagination } from '../components/Pagination'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'

const PAGE_SIZE = 50

type DraftFilters = {
  cims_id: string
  location_id: string
  sub_location_id: string
  user_code: string
  status: BottleStatus | ''
  location_type: string
  department_id: string
  supplier_id: string
  unit: string
  expiry_from: string
  expiry_to: string
  unclassified: boolean
}

const emptyDraft = (): DraftFilters => ({
  cims_id: '',
  location_id: '',
  sub_location_id: '',
  user_code: '',
  status: '',
  location_type: '',
  department_id: '',
  supplier_id: '',
  unit: '',
  expiry_from: '',
  expiry_to: '',
  unclassified: false,
})

function draftToFilters(draft: DraftFilters): BottleFilters {
  const number = (value: string) => (value ? Number(value) : undefined)
  return {
    cims_id: number(draft.cims_id),
    location_id: number(draft.location_id),
    sub_location_id: number(draft.sub_location_id),
    user_code: draft.user_code || undefined,
    status: draft.status || undefined,
    location_type: draft.location_type || undefined,
    department_id: number(draft.department_id),
    supplier_id: number(draft.supplier_id),
    unit: draft.unit || undefined,
    expiry_from: draft.expiry_from || undefined,
    expiry_to: draft.expiry_to || undefined,
    unclassified: draft.unclassified || undefined,
  }
}

export function BottlesPage() {
  const [params] = useSearchParams()
  const initialUnclassified = params.get('unclassified') === 'true'
  const [draft, setDraft] = useState<DraftFilters>(() => ({
    ...emptyDraft(),
    unclassified: initialUnclassified,
  }))
  const [applied, setApplied] = useState<BottleFilters>(() =>
    initialUnclassified ? { unclassified: true } : {},
  )
  const [offset, setOffset] = useState(0)

  const metadata = useResource(
    async () => {
      const [options, locationTypes, locations, userDestinations] =
        await Promise.all([
          api.bottleFilterOptions(),
          api.locationTypes(),
          api.allLocations(),
          api.allSubLocations({ kind: 'USER' }),
        ])
      return { options, locationTypes, locations, userDestinations }
    },
    [],
  )
  const selectedSubLocations = useResource(
    () =>
      draft.location_id
        ? api.allSubLocations({
            location_id: Number(draft.location_id),
          })
        : Promise.resolve([]),
    [draft.location_id],
  )

  const bottles = useResource(
    () => api.bottles(PAGE_SIZE, offset, applied),
    [offset, JSON.stringify(applied)],
  )

  const userDestinations = useMemo(
    () =>
      (metadata.data?.userDestinations ?? [])
        .filter((item) => item.user_code)
        .sort((left, right) => left.name.localeCompare(right.name)),
    [metadata.data],
  )

  function update<Key extends keyof DraftFilters>(
    key: Key,
    value: DraftFilters[Key],
  ) {
    setDraft((current) => {
      const next = { ...current, [key]: value }
      if (key === 'location_id') next.sub_location_id = ''
      if (key === 'location_type' && value) next.unclassified = false
      if (key === 'unclassified' && value) next.location_type = ''
      return next
    })
  }

  function submitFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setOffset(0)
    setApplied(draftToFilters(draft))
  }

  function clearFilters() {
    const clear = emptyDraft()
    setDraft(clear)
    setApplied({})
    setOffset(0)
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="Physical inventory"
        title="All bottles"
        description="Filter the live bottle register by compound, placement, supplier, quantity and expiry."
        actions={
          <span className="page-count">
            {bottles.data?.total.toLocaleString() ?? '—'} bottles
          </span>
        }
      />

      <section className="card filter-card">
        <div className="card-section-heading card-section-heading--compact">
          <div className="heading-with-icon">
            <SlidersHorizontal size={19} />
            <h2>Filters</h2>
          </div>
          <button
            className="button button--quiet button--small"
            type="button"
            onClick={clearFilters}
          >
            <RotateCcw size={15} />
            Reset
          </button>
        </div>
        <form className="filters-grid" onSubmit={submitFilters}>
          <label className="field">
            <span>Compound / CIMS ID</span>
            <input
              inputMode="numeric"
              value={draft.cims_id}
              onChange={(event) => update('cims_id', event.target.value)}
              placeholder="e.g. 500"
            />
          </label>
          <label className="field">
            <span>Location</span>
            <select
              value={draft.location_id}
              onChange={(event) => update('location_id', event.target.value)}
              disabled={!metadata.data}
            >
              <option value="">All locations</option>
              {metadata.data?.locations.map((location) => (
                <option key={location.id} value={location.id}>
                  {location.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Sub-location</span>
            <select
              value={draft.sub_location_id}
              onChange={(event) =>
                update('sub_location_id', event.target.value)
              }
              disabled={!draft.location_id || selectedSubLocations.isLoading}
            >
              <option value="">
                {draft.location_id
                  ? 'All sub-locations in location'
                  : 'Select a location first'}
              </option>
              {selectedSubLocations.data?.map((subLocation) => (
                <option key={subLocation.id} value={subLocation.id}>
                  {subLocation.name}
                  {subLocation.barcode ? ` — ${subLocation.barcode}` : ''}
                  {!subLocation.barcode && subLocation.source_storage_id
                    ? ` — ${subLocation.source_storage_id}`
                    : ''}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>User</span>
            <select
              value={draft.user_code}
              onChange={(event) => update('user_code', event.target.value)}
              disabled={!metadata.data}
            >
              <option value="">All users</option>
              {userDestinations.map((destination) => (
                <option
                  key={destination.user_code}
                  value={destination.user_code ?? ''}
                >
                  {destination.name} ({destination.user_code})
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Status</span>
            <select
              value={draft.status}
              onChange={(event) =>
                update('status', event.target.value as BottleStatus | '')
              }
            >
              <option value="">All statuses</option>
              <option value="AVAILABLE">Available</option>
              <option value="CHECKED_OUT">Checked out</option>
              <option value="DISCARDED">Discarded</option>
              <option value="MISSING">Missing</option>
            </select>
          </label>
          <label className="field">
            <span>Location type</span>
            <select
              value={draft.location_type}
              onChange={(event) =>
                update('location_type', event.target.value)
              }
            >
              <option value="">All location types</option>
              {metadata.data?.locationTypes.map((type) => (
                <option key={type.code} value={type.code}>
                  {type.display_name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Department</span>
            <select
              value={draft.department_id}
              onChange={(event) =>
                update('department_id', event.target.value)
              }
            >
              <option value="">All departments</option>
              {metadata.data?.options.departments.map((department) => (
                <option key={department.id} value={department.id}>
                  {department.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Supplier</span>
            <select
              value={draft.supplier_id}
              onChange={(event) => update('supplier_id', event.target.value)}
            >
              <option value="">All suppliers</option>
              {metadata.data?.options.suppliers.map((supplier) => (
                <option key={supplier.id} value={supplier.id}>
                  {supplier.name || `Supplier ${supplier.source_supplier_id}`}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Unit</span>
            <select
              value={draft.unit}
              onChange={(event) => update('unit', event.target.value)}
            >
              <option value="">All units</option>
              {metadata.data?.options.units.map((unit) => (
                <option key={unit} value={unit}>
                  {unit}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Expiry from</span>
            <input
              type="date"
              value={draft.expiry_from}
              onChange={(event) => update('expiry_from', event.target.value)}
            />
          </label>
          <label className="field">
            <span>Expiry to</span>
            <input
              type="date"
              value={draft.expiry_to}
              onChange={(event) => update('expiry_to', event.target.value)}
            />
          </label>
          <label className="checkbox-field">
            <input
              type="checkbox"
              checked={draft.unclassified}
              onChange={(event) =>
                update('unclassified', event.target.checked)
              }
            />
            <span>
              <strong>Unclassified only</strong>
              Show bottles awaiting a location type.
            </span>
          </label>
          <div className="filter-actions">
            <button className="button button--primary" type="submit">
              <Filter size={16} />
              Apply filters
            </button>
          </div>
        </form>
        {metadata.error && (
          <div className="inline-warning">
            Filter metadata could not be loaded: {metadata.error.message}
          </div>
        )}
      </section>

      <section className="card table-card">
        {bottles.isLoading ? (
          <LoadingState label="Loading bottles…" />
        ) : bottles.error ? (
          <ErrorState error={bottles.error} onRetry={bottles.reload} />
        ) : bottles.data?.items.length ? (
          <>
            <BottleTable bottles={bottles.data.items} />
            <Pagination
              total={bottles.data.total}
              limit={bottles.data.limit}
              offset={bottles.data.offset}
              onChange={setOffset}
            />
          </>
        ) : (
          <EmptyState title="No bottles matched these filters">
            Adjust the current filters or reset them to view all live bottles.
          </EmptyState>
        )}
      </section>

      <div className="page-footnote">
        <Search size={14} aria-hidden="true" />
        Filters are applied server-side; the browser never loads the full
        bottle register.
      </div>
    </div>
  )
}
