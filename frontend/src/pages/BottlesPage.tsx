import { Filter, RotateCcw, Search, SlidersHorizontal } from 'lucide-react'
import { useMemo, useState, type FormEvent } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { BottleFilters, BottleStatus } from '../api/types'
import { BottleTable } from '../components/BottleTable'
import { PageHeader } from '../components/PageHeader'
import { Pagination } from '../components/Pagination'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'

const PAGE_SIZE = 50

type DraftFilters = {
  bottle_id: string
  cims_id: string
  location_id: string
  sub_location_id: string
  user_code: string
  status: BottleStatus | ''
  location_type: string
  supplier_id: string
  unclassified: boolean
}

const emptyDraft = (): DraftFilters => ({
  bottle_id: '',
  cims_id: '',
  location_id: '',
  sub_location_id: '',
  user_code: '',
  status: '',
  location_type: '',
  supplier_id: '',
  unclassified: false,
})

const bottleStatuses: BottleStatus[] = [
  'AVAILABLE',
  'CHECKED_OUT',
  'DISCARDED',
  'MISSING',
]

function draftFromSearchParams(params: URLSearchParams): DraftFilters {
  return {
    bottle_id: params.get('bottle_id') ?? '',
    cims_id: params.get('cims_id') ?? '',
    location_id: params.get('location_id') ?? '',
    sub_location_id: params.get('sub_location_id') ?? '',
    user_code: params.get('user_code') ?? '',
    status:
      bottleStatuses.find((status) => status === params.get('status')) ??
      '',
    location_type: params.get('location_type') ?? '',
    supplier_id: params.get('supplier_id') ?? '',
    unclassified: params.get('unclassified') === 'true',
  }
}

function draftToSearchParams(draft: DraftFilters): URLSearchParams {
  const params = new URLSearchParams()
  const values = {
    bottle_id: draft.bottle_id.trim(),
    cims_id: draft.cims_id.trim(),
    location_id: draft.location_id,
    sub_location_id: draft.sub_location_id,
    user_code: draft.user_code,
    status: draft.status,
    location_type: draft.location_type,
    supplier_id: draft.supplier_id,
  }
  for (const [name, value] of Object.entries(values)) {
    if (value) params.set(name, value)
  }
  if (draft.unclassified) params.set('unclassified', 'true')
  return params
}

function offsetFromSearchParams(params: URLSearchParams): number {
  const value = Number(params.get('offset') ?? 0)
  return Number.isInteger(value) && value >= 0 ? value : 0
}

function draftToFilters(draft: DraftFilters): BottleFilters {
  const number = (value: string) => (value ? Number(value) : undefined)
  return {
    bottle_id: draft.bottle_id.trim() || undefined,
    cims_id: number(draft.cims_id),
    location_id: number(draft.location_id),
    sub_location_id: number(draft.sub_location_id),
    user_code: draft.user_code || undefined,
    status: draft.status || undefined,
    location_type: draft.location_type || undefined,
    supplier_id: number(draft.supplier_id),
    unclassified: draft.unclassified || undefined,
  }
}

export function BottlesPage() {
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  const serializedSearchParams = searchParams.toString()
  const appliedDraft = useMemo(
    () =>
      draftFromSearchParams(
        new URLSearchParams(serializedSearchParams),
      ),
    [serializedSearchParams],
  )
  const applied = useMemo(
    () => draftToFilters(appliedDraft),
    [appliedDraft],
  )
  const offset = offsetFromSearchParams(searchParams)
  const [draftState, setDraftState] = useState(() => ({
    search: serializedSearchParams,
    value: appliedDraft,
  }))
  const draft =
    draftState.search === serializedSearchParams
      ? draftState.value
      : appliedDraft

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
    setDraftState((current) => {
      const currentDraft =
        current.search === serializedSearchParams
          ? current.value
          : appliedDraft
      const next = { ...currentDraft, [key]: value }
      if (key === 'location_id') next.sub_location_id = ''
      if (key === 'location_type' && value) next.unclassified = false
      if (key === 'unclassified' && value) next.location_type = ''
      return { search: serializedSearchParams, value: next }
    })
  }

  function submitFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSearchParams(draftToSearchParams(draft))
  }

  function clearFilters() {
    const clear = emptyDraft()
    setDraftState({ search: '', value: clear })
    setSearchParams(new URLSearchParams())
  }

  function changeOffset(nextOffset: number) {
    const next = new URLSearchParams(searchParams)
    if (nextOffset > 0) next.set('offset', String(nextOffset))
    else next.delete('offset')
    setSearchParams(next)
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="Physical inventory"
        title="All bottles"
        description="Search the live bottle register by bottle ID, compound, placement, supplier and status."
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
            <span>Bottle ID</span>
            <input
              value={draft.bottle_id}
              onChange={(event) =>
                update('bottle_id', event.target.value)
              }
              placeholder="e.g. B78758"
              maxLength={67}
            />
          </label>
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
              <option value="">
                {draft.bottle_id.trim()
                  ? 'All statuses'
                  : 'Active statuses'}
              </option>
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
            <BottleTable
              bottles={bottles.data.items}
              showStructure
              showExpiry={false}
              showOpenAction={false}
              bottlesListUrl={`${location.pathname}${location.search}`}
            />
            <Pagination
              total={bottles.data.total}
              limit={bottles.data.limit}
              offset={bottles.data.offset}
              onChange={changeOffset}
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
