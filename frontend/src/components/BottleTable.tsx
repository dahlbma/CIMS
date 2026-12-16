import { ExternalLink } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Bottle } from '../api/types'
import { formatDate, formatQuantity } from '../utils/format'
import { StatusBadge, TypeBadge } from './Badges'
import { CompoundStructure } from './CompoundStructure'

export function BottleTable({
  bottles,
  showCompound = true,
  showDestination = true,
  showStructure = false,
  showExpiry = true,
  showOpenAction = true,
  bottlesListUrl,
}: {
  bottles: Bottle[]
  showCompound?: boolean
  showDestination?: boolean
  showStructure?: boolean
  showExpiry?: boolean
  showOpenAction?: boolean
  bottlesListUrl?: string
}) {
  return (
    <div className="table-scroll">
      <table className="data-table bottle-table">
        <thead>
          <tr>
            <th>Bottle</th>
            {showStructure && <th>Structure</th>}
            {showCompound && <th>Compound</th>}
            <th>Type</th>
            <th>Quantity</th>
            {showDestination && <th>Current location</th>}
            <th>Status</th>
            {showExpiry && <th>Expiry</th>}
            {showOpenAction && <th aria-label="Open bottle" />}
          </tr>
        </thead>
        <tbody>
          {bottles.map((bottle) => (
            <tr key={bottle.bottle_id}>
              <td>
                <Link
                  className="primary-cell-link"
                  to={`/bottles/${encodeURIComponent(bottle.bottle_id)}`}
                  state={bottlesListUrl ? { bottlesListUrl } : undefined}
                >
                  {bottle.bottle_id}
                </Link>
                {bottle.is_placeholder_id && (
                  <span className="row-note">Temporary ID</span>
                )}
              </td>
              {showStructure && (
                <td className="bottle-table__structure">
                  <CompoundStructure
                    cimsId={bottle.cims_id}
                    status={bottle.structure_status}
                  />
                </td>
              )}
              {showCompound && (
                <td>
                  <Link
                    className="compound-link"
                    to={`/compounds/${bottle.cims_id}`}
                  >
                    {bottle.compound_name}
                  </Link>
                  <span className="row-note">CIMS {bottle.cims_id}</span>
                </td>
              )}
              <td>
                <TypeBadge type={bottle.location_type} />
              </td>
              <td>{formatQuantity(bottle.quantity_value, bottle.quantity_unit)}</td>
              {showDestination && (
                <td>
                  <strong className="destination-name">
                    {bottle.sub_location_name}
                  </strong>
                  <span className="row-note">
                    {bottle.sub_location_kind === 'USER'
                      ? bottle.sub_location_barcode ||
                        bottle.sub_location_scanner_label ||
                        bottle.user_code ||
                        'Barcode unavailable'
                      : bottle.location_name || 'Location unavailable'}
                  </span>
                </td>
              )}
              <td>
                <StatusBadge status={bottle.status} />
              </td>
              {showExpiry && <td>{formatDate(bottle.expiry_date)}</td>}
              {showOpenAction && (
                <td>
                  <Link
                    className="table-action"
                    to={`/bottles/${encodeURIComponent(bottle.bottle_id)}`}
                    state={bottlesListUrl ? { bottlesListUrl } : undefined}
                    aria-label={`Open bottle ${bottle.bottle_id}`}
                  >
                    <ExternalLink size={16} />
                  </Link>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
