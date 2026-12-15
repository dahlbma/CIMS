import {
  ChevronDown,
  ChevronRight,
  MapPin,
  Package,
  Printer,
  ScanLine,
  Search,
  UserRoundCog,
} from 'lucide-react'
import {
  useMemo,
  useState,
  type Dispatch,
  type SetStateAction,
} from 'react'
import { api } from '../api/client'
import type { Location, SubLocation } from '../api/types'
import { BottleTable } from '../components/BottleTable'
import { PageHeader } from '../components/PageHeader'
import { Pagination } from '../components/Pagination'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'
import { titleCase } from '../utils/format'

const BOTTLE_PAGE_SIZE = 25

export function LocationsPage() {
  const [search, setSearch] = useState('')
  const [expandedLocations, setExpandedLocations] = useState<Set<number>>(
    () => new Set(),
  )
  const [expandedSubLocations, setExpandedSubLocations] = useState<
    Set<number>
  >(() => new Set())
  const hierarchy = useResource(
    async () => {
      const [locations, subLocations] = await Promise.all([
        api.allLocations(),
        api.allSubLocations(),
      ])
      return { locations, subLocations }
    },
    [],
  )

  const subLocationsByLocation = useMemo(() => {
    const grouped = new Map<number, SubLocation[]>()
    for (const subLocation of hierarchy.data?.subLocations ?? []) {
      const group = grouped.get(subLocation.location_id) ?? []
      group.push(subLocation)
      grouped.set(subLocation.location_id, group)
    }
    for (const group of grouped.values()) {
      group.sort((left, right) =>
        left.name.localeCompare(right.name, undefined, {
          numeric: true,
          sensitivity: 'base',
        }),
      )
    }
    return grouped
  }, [hierarchy.data])

  const normalizedSearch = search.trim().toLocaleLowerCase()
  const visibleLocations = useMemo(() => {
    const locations = hierarchy.data?.locations ?? []
    if (!normalizedSearch) return locations
    return locations.filter((location) => {
      if (locationMatches(location, normalizedSearch)) return true
      return (subLocationsByLocation.get(location.id) ?? []).some(
        (subLocation) =>
          subLocationMatches(subLocation, normalizedSearch),
      )
    })
  }, [
    hierarchy.data,
    normalizedSearch,
    subLocationsByLocation,
  ])

  if (hierarchy.isLoading) {
    return <LoadingState label="Loading location hierarchy…" />
  }
  if (hierarchy.error) {
    return (
      <ErrorState error={hierarchy.error} onRetry={hierarchy.reload} />
    )
  }
  if (!hierarchy.data) return null

  const searchActive = Boolean(normalizedSearch)

  function toggleSet(
    setter: Dispatch<SetStateAction<Set<number>>>,
    id: number,
  ) {
    setter((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function expandLocations() {
    setExpandedLocations(
      new Set(visibleLocations.map((location) => location.id)),
    )
  }

  function collapseAll() {
    setExpandedLocations(new Set())
    setExpandedSubLocations(new Set())
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="Physical hierarchy"
        title="Locations"
        description="Explore rooms and user destinations, then expand a sub-location to inspect its live bottles."
        actions={
          <span className="page-count">
            {hierarchy.data.locations.length.toLocaleString()} locations
          </span>
        }
      />

      <section className="card locations-card">
        <div className="locations-toolbar">
          <label className="field field--grow">
            <span>Search locations and sub-locations</span>
            <div className="input-with-icon">
              <Search size={16} aria-hidden="true" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Name, room barcode, storage barcode or user code"
              />
            </div>
          </label>
          <div className="locations-toolbar__actions">
            <button
              className="button button--secondary button--small"
              type="button"
              onClick={expandLocations}
              disabled={visibleLocations.length === 0}
            >
              Expand locations
            </button>
            <button
              className="button button--quiet button--small"
              type="button"
              onClick={collapseAll}
              disabled={
                expandedLocations.size === 0 &&
                expandedSubLocations.size === 0
              }
            >
              Collapse all
            </button>
          </div>
        </div>

        {visibleLocations.length ? (
          <ul className="location-tree">
            {visibleLocations.map((location) => {
              const allSubLocations =
                subLocationsByLocation.get(location.id) ?? []
              const locationIsMatch = locationMatches(
                location,
                normalizedSearch,
              )
              const visibleSubLocations =
                searchActive && !locationIsMatch
                  ? allSubLocations.filter((subLocation) =>
                      subLocationMatches(
                        subLocation,
                        normalizedSearch,
                      ),
                    )
                  : allSubLocations
              const isExpanded =
                searchActive || expandedLocations.has(location.id)

              return (
                <LocationNode
                  key={location.id}
                  location={location}
                  subLocations={visibleSubLocations}
                  isExpanded={isExpanded}
                  searchActive={searchActive}
                  expandedSubLocations={expandedSubLocations}
                  onToggle={() =>
                    toggleSet(setExpandedLocations, location.id)
                  }
                  onToggleSubLocation={(subLocationId) =>
                    toggleSet(
                      setExpandedSubLocations,
                      subLocationId,
                    )
                  }
                />
              )
            })}
          </ul>
        ) : (
          <EmptyState title="No locations matched this search">
            Try a room name, scanner label or user code.
          </EmptyState>
        )}
      </section>
    </div>
  )
}

type LocationNodeProps = {
  location: Location
  subLocations: SubLocation[]
  isExpanded: boolean
  searchActive: boolean
  expandedSubLocations: Set<number>
  onToggle: () => void
  onToggleSubLocation: (subLocationId: number) => void
}

function LocationNode({
  location,
  subLocations,
  isExpanded,
  searchActive,
  expandedSubLocations,
  onToggle,
  onToggleSubLocation,
}: LocationNodeProps) {
  const childId = `location-${location.id}-sub-locations`
  const detail = [
    location.building,
    location.floor,
    location.property_name,
    location.source_room_barcode,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <li className="location-tree__location">
      <button
        className={`location-tree__row ${
          isExpanded ? 'location-tree__row--expanded' : ''
        }`}
        type="button"
        aria-expanded={isExpanded}
        aria-controls={childId}
        onClick={onToggle}
        disabled={searchActive}
      >
        <span className="location-tree__chevron">
          {isExpanded ? (
            <ChevronDown size={17} aria-hidden="true" />
          ) : (
            <ChevronRight size={17} aria-hidden="true" />
          )}
        </span>
        <span className="location-tree__icon location-tree__icon--location">
          <MapPin size={18} aria-hidden="true" />
        </span>
        <span className="location-tree__copy">
          <strong>{location.name}</strong>
          <small>
            {detail || `${titleCase(location.kind)} location`}
          </small>
        </span>
        <span className="location-tree__meta">
          <span className="badge badge--muted">
            {titleCase(location.kind)}
          </span>
          <span>{subLocations.length} sub-locations</span>
        </span>
      </button>

      {isExpanded && (
        <ul
          className="location-tree__children"
          id={childId}
          aria-label={`Sub-locations in ${location.name}`}
        >
          {subLocations.length ? (
            subLocations.map((subLocation) => (
              <SubLocationNode
                key={subLocation.id}
                subLocation={subLocation}
                isExpanded={expandedSubLocations.has(subLocation.id)}
                onToggle={() =>
                  onToggleSubLocation(subLocation.id)
                }
              />
            ))
          ) : (
            <li className="location-tree__empty">
              No sub-locations are assigned to this location.
            </li>
          )}
        </ul>
      )}
    </li>
  )
}

type SubLocationNodeProps = {
  subLocation: SubLocation
  isExpanded: boolean
  onToggle: () => void
}

function SubLocationNode({
  subLocation,
  isExpanded,
  onToggle,
}: SubLocationNodeProps) {
  const [isPrinting, setIsPrinting] = useState(false)
  const [printMessage, setPrintMessage] = useState<string | null>(null)
  const [printError, setPrintError] = useState<string | null>(null)
  const childId = `sub-location-${subLocation.id}-bottles`
  const Icon =
    subLocation.kind === 'USER'
      ? UserRoundCog
      : subLocation.kind === 'STORAGE'
        ? ScanLine
        : MapPin
  const accepted =
    subLocation.accepted_location_types.length > 0
      ? subLocation.accepted_location_types
          .map(titleCase)
          .join(', ')
      : subLocation.kind === 'USER'
        ? 'Accepts any type'
        : 'No accepted types'

  async function printSubLocationLabel() {
    setIsPrinting(true)
    setPrintMessage(null)
    setPrintError(null)
    try {
      const result = await api.printSubLocationLabel(subLocation.id)
      setPrintMessage(
        `Sublocation label ${result.barcode} was submitted to ${result.printer}.`,
      )
    } catch (error) {
      setPrintError(
        error instanceof Error
          ? error.message
          : 'The sublocation label could not be printed.',
      )
    } finally {
      setIsPrinting(false)
    }
  }

  return (
    <li className="location-tree__sub-location">
      <div className="location-tree__sub-location-header">
        <button
          className={`location-tree__row location-tree__row--sub ${
            isExpanded ? 'location-tree__row--expanded' : ''
          }`}
          type="button"
          aria-expanded={isExpanded}
          aria-controls={childId}
          onClick={onToggle}
        >
          <span className="location-tree__chevron">
            {isExpanded ? (
              <ChevronDown size={16} aria-hidden="true" />
            ) : (
              <ChevronRight size={16} aria-hidden="true" />
            )}
          </span>
          <span
            className={`location-tree__icon location-tree__icon--${subLocation.kind.toLowerCase()}`}
          >
            <Icon size={17} aria-hidden="true" />
          </span>
          <span className="location-tree__copy">
            <strong>{subLocation.name}</strong>
            <small>
              {subLocation.scanner_label
                ? `Scanner label ${subLocation.scanner_label} · `
                : ''}
              {accepted}
            </small>
          </span>
          <span className="location-tree__meta">
            <span className="badge badge--type">
              {titleCase(subLocation.kind)}
            </span>
            {subLocation.user_code && (
              <span className="mono">{subLocation.user_code}</span>
            )}
          </span>
        </button>
        <button
          className="button button--secondary button--small location-tree__print-button"
          type="button"
          aria-label={`Print sublocation label for ${subLocation.name}`}
          disabled={!subLocation.barcode || isPrinting}
          title={
            subLocation.barcode
              ? undefined
              : 'This sublocation has no barcode to print.'
          }
          onClick={() => void printSubLocationLabel()}
        >
          <Printer size={15} aria-hidden="true" />
          {isPrinting ? 'Printing…' : 'Print sublocation'}
        </button>
      </div>
      {printMessage && (
        <div
          className="location-tree__print-feedback location-tree__print-feedback--success"
          role="status"
        >
          {printMessage}
        </div>
      )}
      {printError && (
        <div
          className="location-tree__print-feedback location-tree__print-feedback--error"
          role="alert"
        >
          {printError}
        </div>
      )}
      {isExpanded && (
        <SubLocationBottles
          id={childId}
          subLocation={subLocation}
        />
      )}
    </li>
  )
}

function SubLocationBottles({
  id,
  subLocation,
}: {
  id: string
  subLocation: SubLocation
}) {
  const [offset, setOffset] = useState(0)
  const bottles = useResource(
    () =>
      api.bottles(BOTTLE_PAGE_SIZE, offset, {
        sub_location_id: subLocation.id,
      }),
    [subLocation.id, offset],
  )

  return (
    <div className="location-bottles" id={id}>
      <div className="location-bottles__heading">
        <div className="heading-with-icon">
          <Package size={16} aria-hidden="true" />
          <strong>Bottles at {subLocation.name}</strong>
        </div>
        <span>
          {bottles.data
            ? `${bottles.data.total.toLocaleString()} bottles`
            : 'Loading count…'}
        </span>
      </div>
      {bottles.isLoading ? (
        <LoadingState label="Loading bottles…" />
      ) : bottles.error ? (
        <ErrorState error={bottles.error} onRetry={bottles.reload} />
      ) : bottles.data?.items.length ? (
        <>
          <BottleTable
            bottles={bottles.data.items}
            showDestination={false}
          />
          <Pagination
            total={bottles.data.total}
            limit={bottles.data.limit}
            offset={bottles.data.offset}
            onChange={setOffset}
          />
        </>
      ) : (
        <div className="location-bottles__empty">
          No live bottles are currently stored here.
        </div>
      )}
    </div>
  )
}

function locationMatches(
  location: Location,
  search: string,
) {
  if (!search) return false
  return [
    location.name,
    location.source_room_barcode,
    location.room_database,
    location.directory_path,
    location.property_name,
    location.building,
    location.floor,
    location.kind,
  ].some((value) => value?.toLocaleLowerCase().includes(search))
}

function subLocationMatches(
  subLocation: SubLocation,
  search: string,
) {
  if (!search) return false
  return [
    subLocation.name,
    subLocation.barcode,
    subLocation.scanner_label,
    subLocation.user_code,
    subLocation.kind,
    ...subLocation.accepted_location_types,
  ].some((value) => value?.toLocaleLowerCase().includes(search))
}
