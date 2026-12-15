import {
  ArrowLeft,
  Factory,
  FlaskConical,
  History,
  MapPin,
  Package,
  Printer,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { BottleMutation } from '../api/types'
import { StatusBadge, TypeBadge } from '../components/Badges'
import { BottleOperations } from '../components/BottleOperations'
import { PageHeader } from '../components/PageHeader'
import { ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'
import {
  formatDate,
  formatDateTime,
  formatQuantity,
  titleCase,
} from '../utils/format'

export function BottleDetailPage() {
  const location = useLocation()
  const bottleId = decodeURIComponent(
    useParams<{ bottleId: string }>().bottleId ?? '',
  )
  const bottlesListUrl = (
    location.state as { bottlesListUrl?: unknown } | null
  )?.bottlesListUrl
  const bottle = useResource(() => api.bottle(bottleId), [bottleId])
  const events = useResource(
    () => api.bottleEvents(bottleId, 100, 0),
    [bottleId],
  )
  const [latestMutation, setLatestMutation] =
    useState<BottleMutation | null>(null)
  const [isPrintingLabel, setIsPrintingLabel] = useState(false)
  const [printMessage, setPrintMessage] = useState<string | null>(null)
  const [printError, setPrintError] = useState<string | null>(null)

  if (!bottleId) {
    return <ErrorState error={new Error('The bottle ID is missing.')} />
  }
  if (bottle.isLoading && !bottle.data) {
    return <LoadingState label="Loading bottle…" />
  }
  if (bottle.error) {
    return <ErrorState error={bottle.error} onRetry={bottle.reload} />
  }
  if (!bottle.data) return null
  const activeMutation =
    latestMutation?.bottle.bottle_id === bottleId ? latestMutation : null
  const item = activeMutation?.bottle ?? bottle.data

  async function printBottleLabel() {
    setIsPrintingLabel(true)
    setPrintMessage(null)
    setPrintError(null)
    try {
      const result = await api.printBottleLabel(item.bottle_id)
      setPrintMessage(
        `Bottle label ${result.barcode} was submitted to ${result.printer}.`,
      )
    } catch (error) {
      setPrintError(
        error instanceof Error
          ? error.message
          : 'The bottle label could not be printed.',
      )
    } finally {
      setIsPrintingLabel(false)
    }
  }

  const fetchedEvents = events.data?.items ?? []
  const visibleEvents = activeMutation
    ? [
        activeMutation.event,
        ...fetchedEvents.filter(
          (event) => event.id !== activeMutation.event.id,
        ),
      ]
    : fetchedEvents

  return (
    <div className="page-stack">
      <Link
        className="back-link"
        to={
          typeof bottlesListUrl === 'string' &&
          (bottlesListUrl === '/bottles' ||
            bottlesListUrl.startsWith('/bottles?'))
            ? bottlesListUrl
            : '/bottles'
        }
      >
        <ArrowLeft size={16} />
        All bottles
      </Link>
      <PageHeader
        eyebrow={`Bottle ${item.bottle_id}`}
        title={item.compound_name}
        description={`CIMS ${item.cims_id} · ${item.registration_local_name || 'Source registration'}`}
        actions={
          <>
            <button
              className="button button--secondary button--small"
              type="button"
              disabled={isPrintingLabel}
              onClick={() => void printBottleLabel()}
            >
              <Printer size={16} aria-hidden="true" />
              {isPrintingLabel ? 'Printing…' : 'Print bottle'}
            </button>
            <TypeBadge type={item.location_type} />
            <StatusBadge status={item.status} />
          </>
        }
      />

      {printMessage && (
        <div className="notice notice--success" role="status">
          <strong>Label submitted</strong>
          <span>{printMessage}</span>
        </div>
      )}
      {printError && (
        <div className="notice notice--warning" role="alert">
          <strong>Label print failed</strong>
          <span>{printError}</span>
        </div>
      )}

      {item.status === 'DISCARDED' && (
        <div className="notice notice--danger" role="status">
          <strong>This bottle is discarded</strong>
          <span>
            {item.discarded_at
              ? `Discarded on ${formatDate(item.discarded_at)}. `
              : ''}
            The record and its audit history are retained in CIMS.
          </span>
        </div>
      )}
      {!item.location_type && (
        <div className="notice notice--warning">
          <strong>Classification needed</strong>
          <span>
            This imported bottle has no location type. Its first move to a
            single-type physical location will assign that type
            automatically.
          </span>
        </div>
      )}
      {item.sub_location_kind === 'STORAGE' &&
        !item.sub_location_barcode &&
        item.sub_location_scanner_label && (
          <div className="notice notice--info">
            <strong>Storage barcode missing</strong>
            <span>
              Use Storageid <code>{item.sub_location_scanner_label}</code> as
              the scanner label for this location.
            </span>
          </div>
        )}

      <section className="detail-summary-grid">
        <article className="summary-tile">
          <Package size={20} />
          <span>Quantity</span>
          <strong>{formatQuantity(item.quantity_value, item.quantity_unit)}</strong>
        </article>
        <article className="summary-tile">
          <MapPin size={20} />
          <span>Current location</span>
          <strong>{item.sub_location_name}</strong>
          <small>{item.location_name || item.sub_location_kind}</small>
        </article>
        <article className="summary-tile">
          <Factory size={20} />
          <span>Supplier</span>
          <strong>{item.supplier_name || 'Not supplied'}</strong>
          <small>{item.batch_number ? `Batch ${item.batch_number}` : 'No batch reference'}</small>
        </article>
      </section>

      <section className="detail-columns">
        <article className="card detail-card">
          <div className="detail-card__heading">
            <FlaskConical size={20} />
            <h2>Bottle record</h2>
          </div>
          <dl className="detail-grid detail-grid--wide">
            <div>
              <dt>Bottle ID</dt>
              <dd className="mono">{item.bottle_id}</dd>
            </div>
            <div>
              <dt>Created by</dt>
              <dd className="mono">{item.created_by_user_code || '—'}</dd>
            </div>
            <div>
              <dt>Discarded</dt>
              <dd>
                {item.status === 'DISCARDED' ? (
                  <span className="badge badge--status badge--discarded">
                    Yes
                  </span>
                ) : (
                  'No'
                )}
              </dd>
            </div>
            <div>
              <dt>Discarded date</dt>
              <dd>{formatDate(item.discarded_at)}</dd>
            </div>
            <div>
              <dt>Location type</dt>
              <dd><TypeBadge type={item.location_type} /></dd>
            </div>
            <div>
              <dt>Normalized quantity</dt>
              <dd>
                {formatQuantity(
                  item.normalized_quantity_value,
                  item.normalized_quantity_unit,
                )}
              </dd>
            </div>
            <div>
              <dt>Purchaser</dt>
              <dd>{item.purchaser_reference || '—'}</dd>
            </div>
            <div>
              <dt>Article number</dt>
              <dd>{item.article_number || '—'}</dd>
            </div>
            <div>
              <dt>Concentration</dt>
              <dd>{item.concentration || '—'}</dd>
            </div>
            <div>
              <dt>Package</dt>
              <dd>
                {[item.package_size, item.package_unit].filter(Boolean).join(' ') ||
                  '—'}
              </dd>
            </div>
            <div>
              <dt>Quality</dt>
              <dd>{item.quality || '—'}</dd>
            </div>
          </dl>
          {item.free_text && (
            <div className="detail-note">
              <span>Transaction free text</span>
              <p>{item.free_text}</p>
            </div>
          )}
        </article>

        <article className="card detail-card">
          <div className="detail-card__heading">
            <MapPin size={20} />
            <h2>Source registration</h2>
          </div>
          <dl className="detail-grid detail-grid--wide">
            <div>
              <dt>Inventory ID</dt>
              <dd>{item.source_inventory_id ?? '—'}</dd>
            </div>
            <div>
              <dt>Source year</dt>
              <dd>{item.source_year ?? '—'}</dd>
            </div>
            <div>
              <dt>Department</dt>
              <dd>{item.department_name || '—'}</dd>
            </div>
            <div>
              <dt>Local name</dt>
              <dd>{item.registration_local_name || '—'}</dd>
            </div>
            <div>
              <dt>Location kind</dt>
              <dd>{titleCase(item.sub_location_kind)}</dd>
            </div>
            <div>
              <dt>Scanner label</dt>
              <dd>{item.sub_location_scanner_label || item.user_code || '—'}</dd>
            </div>
          </dl>
          {item.registration_comment && (
            <div className="detail-note">
              <span>Registration comment</span>
              <p>{item.registration_comment}</p>
            </div>
          )}
          {item.discard_reason && (
            <div className="detail-note detail-note--danger">
              <span>Discard reason</span>
              <p>{item.discard_reason}</p>
            </div>
          )}
        </article>
      </section>

      <BottleOperations
        bottle={item}
        onChanged={(mutation) => {
          setLatestMutation(mutation ?? null)
          bottle.reload()
          events.reload()
        }}
      />

      <section className="card timeline-card">
        <div className="card-section-heading">
          <div>
            <span className="eyebrow">Audit</span>
            <h2>Event history</h2>
          </div>
          <History size={21} />
        </div>
        {events.isLoading && !events.data && !activeMutation ? (
          <LoadingState label="Loading event history…" />
        ) : (
          <>
            {events.error && (
              <ErrorState error={events.error} onRetry={events.reload} />
            )}
            <ol className="timeline">
              {visibleEvents.map((event) => (
                <li key={event.id} className="timeline__item">
                  <div className="timeline__marker" />
                  <div className="timeline__content">
                    <div className="timeline__heading">
                      <strong>{titleCase(event.event_type)}</strong>
                      <time>{formatDateTime(event.occurred_at)}</time>
                    </div>
                    <div className="timeline__meta">
                      {event.actor_user_code
                        ? event.actor_user_display_name
                          ? `By ${event.actor_user_display_name} (${event.actor_user_code})`
                          : `By ${event.actor_user_code}`
                        : event.actor_user_display_name
                          ? `By ${event.actor_user_display_name}`
                          : 'System/import event'}
                      {event.previous_status &&
                        ` · ${titleCase(event.previous_status)} → ${titleCase(
                          event.new_status || event.previous_status,
                        )}`}
                    </div>
                    {event.note && <p>{event.note}</p>}
                  </div>
                </li>
              ))}
            </ol>
          </>
        )}
      </section>
    </div>
  )
}
