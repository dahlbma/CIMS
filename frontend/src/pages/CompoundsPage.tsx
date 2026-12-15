import {
  ArrowDown,
  ArrowUp,
  Atom,
  ChevronsUpDown,
  Search,
} from 'lucide-react'
import { useRef, type FormEvent } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { MolecularWeightOrder } from '../api/types'
import { useAuth } from '../auth/context'
import { isAdminRole } from '../auth/roles'
import { CompoundStructure } from '../components/CompoundStructure'
import { PageHeader } from '../components/PageHeader'
import { Pagination } from '../components/Pagination'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'
import { formatMolecularWeight } from '../utils/format'

const PAGE_SIZE = 25

export function CompoundsPage() {
  const { principal } = useAuth()
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  const search = searchParams.get('search')?.trim() || undefined
  const molecularWeightOrderParam = searchParams.get(
    'molecular_weight_order',
  )
  const molecularWeightOrder =
    molecularWeightOrderParam === 'asc' ||
    molecularWeightOrderParam === 'desc'
      ? molecularWeightOrderParam
      : undefined
  const parsedOffset = Number(searchParams.get('offset') ?? 0)
  const offset =
    Number.isInteger(parsedOffset) && parsedOffset >= 0 ? parsedOffset : 0
  const searchInput = useRef<HTMLInputElement>(null)

  const compounds = useResource(
    () =>
      api.compounds(
        PAGE_SIZE,
        offset,
        search,
        molecularWeightOrder,
      ),
    [offset, search, molecularWeightOrder],
  )

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const nextSearch = searchInput.current?.value.trim() ?? ''
    if (searchInput.current) searchInput.current.value = nextSearch
    updateListParams({
      search: nextSearch || null,
      offset: 0,
    })
  }

  function updateListParams(
    changes: Partial<{
      search: string | null
      molecularWeightOrder: MolecularWeightOrder | null
      offset: number
    }>,
  ) {
    const next = new URLSearchParams(searchParams)
    if (changes.search !== undefined) {
      if (changes.search) next.set('search', changes.search)
      else next.delete('search')
    }
    if (changes.molecularWeightOrder !== undefined) {
      if (changes.molecularWeightOrder) {
        next.set(
          'molecular_weight_order',
          changes.molecularWeightOrder,
        )
      } else {
        next.delete('molecular_weight_order')
      }
    }
    if (changes.offset !== undefined) {
      if (changes.offset > 0) next.set('offset', String(changes.offset))
      else next.delete('offset')
    }
    setSearchParams(next)
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="Catalogue"
        title="Compounds"
        description="Find catalogue chemicals by CIMS ID, product name or CAS number."
        actions={
          isAdminRole(principal?.role) ? (
            <Link
              className="button button--primary"
              to="/compounds/new"
            >
              <Atom size={16} />
              Register new structure
            </Link>
          ) : undefined
        }
      />

      <section className="card toolbar-card">
        <form className="search-form" onSubmit={submitSearch}>
          <label className="field field--grow">
            <span>Search compounds</span>
            <div className="input-with-icon">
              <Search size={17} aria-hidden="true" />
              <input
                key={search ?? ''}
                ref={searchInput}
                defaultValue={search ?? ''}
                placeholder="Name, CAS or CIMS ID"
              />
            </div>
          </label>
          <button className="button button--primary" type="submit">
            Search
          </button>
          {search && (
            <button
              className="button button--quiet"
              type="button"
              onClick={() => {
                updateListParams({ search: null, offset: 0 })
              }}
            >
              Clear
            </button>
          )}
        </form>
      </section>

      <section className="card table-card">
        {compounds.isLoading ? (
          <LoadingState label="Loading compounds…" />
        ) : compounds.error ? (
          <ErrorState error={compounds.error} onRetry={compounds.reload} />
        ) : compounds.data?.items.length ? (
          <>
            <div className="table-scroll">
              <table className="data-table compounds-table">
                <thead>
                  <tr>
                    <th>Structure</th>
                    <th>Compound</th>
                    <th>CAS</th>
                    <th
                      aria-sort={
                        molecularWeightOrder === 'desc'
                          ? 'descending'
                          : molecularWeightOrder === 'asc'
                            ? 'ascending'
                            : 'none'
                      }
                    >
                      <button
                        className="table-sort-button"
                        type="button"
                        aria-label={
                          molecularWeightOrder === 'desc'
                            ? 'Sort MW from low to high'
                            : 'Sort MW from high to low'
                        }
                        onClick={() => {
                          updateListParams({
                            molecularWeightOrder:
                              molecularWeightOrder === 'desc'
                                ? 'asc'
                                : 'desc',
                            offset: 0,
                          })
                        }}
                      >
                        MW
                        {molecularWeightOrder === 'desc' ? (
                          <ArrowDown size={13} aria-hidden="true" />
                        ) : molecularWeightOrder === 'asc' ? (
                          <ArrowUp size={13} aria-hidden="true" />
                        ) : (
                          <ChevronsUpDown size={13} aria-hidden="true" />
                        )}
                      </button>
                    </th>
                    <th>CIMS ID</th>
                    <th>Bottle locations</th>
                  </tr>
                </thead>
                <tbody>
                  {compounds.data.items.map((compound) => (
                    <tr key={compound.cims_id}>
                      <td>
                        <CompoundStructure
                          cimsId={compound.cims_id}
                          status={compound.structure_status}
                        />
                      </td>
                      <td>
                        <Link
                          className="compound-title-link"
                          to={`/compounds/${compound.cims_id}`}
                          state={{
                            compoundsListUrl: `${location.pathname}${location.search}`,
                          }}
                        >
                          {compound.name_prefix}
                          {compound.name}
                        </Link>
                      </td>
                      <td className="mono">{compound.cas_number || '—'}</td>
                      <td className="mono">
                        {formatMolecularWeight(compound.molecular_weight)}
                      </td>
                      <td className="mono">{compound.cims_id}</td>
                      <td>
                        {compound.bottle_locations.length ? (
                          <div className="compound-bottle-locations">
                            {compound.bottle_locations.map(
                              (bottle, index) => (
                                <span
                                  className="compound-bottle-location"
                                  key={bottle.bottle_id}
                                >
                                  <Link
                                    className="mono"
                                    to={`/bottles/${encodeURIComponent(
                                      bottle.bottle_id,
                                    )}`}
                                  >
                                    {bottle.bottle_id}
                                  </Link>{' '}
                                  {bottle.sub_location_name}
                                  {index < compound.bottle_locations.length - 1
                                    ? ', '
                                    : ''}
                                </span>
                              ),
                            )}
                          </div>
                        ) : (
                          '—'
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              total={compounds.data.total}
              limit={compounds.data.limit}
              offset={compounds.data.offset}
              onChange={(nextOffset) =>
                updateListParams({ offset: nextOffset })
              }
            />
          </>
        ) : (
          <EmptyState title="No compounds matched">
            Try another CIMS ID, compound name or CAS number.
          </EmptyState>
        )}
      </section>
    </div>
  )
}
