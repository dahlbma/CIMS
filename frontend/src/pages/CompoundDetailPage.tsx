import {
  ArrowLeft,
  Atom,
  Boxes,
  Dna,
  ExternalLink,
  PackagePlus,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../auth/context'
import { isAdminRole } from '../auth/roles'
import { StructureBadge } from '../components/Badges'
import { BottleTable } from '../components/BottleTable'
import { AddBottlePanel } from '../components/AddBottlePanel'
import { CompoundStructure } from '../components/CompoundStructure'
import { PageHeader } from '../components/PageHeader'
import { Pagination } from '../components/Pagination'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'
import { formatMolecularWeight } from '../utils/format'

export function CompoundDetailPage() {
  const cimsId = Number(useParams<{ cimsId: string }>().cimsId)
  const location = useLocation()
  const { principal } = useAuth()
  const [offset, setOffset] = useState(0)
  const [showAddBottle, setShowAddBottle] = useState(false)
  const compound = useResource(() => api.compound(cimsId), [cimsId])
  const bottles = useResource(
    () => api.compoundBottles(cimsId, 50, offset),
    [cimsId, offset],
  )
  const compoundsListUrl =
    (
      location.state as
        | { compoundsListUrl?: unknown }
        | null
    )?.compoundsListUrl

  if (!Number.isInteger(cimsId) || cimsId <= 0) {
    return <ErrorState error={new Error('The CIMS ID in this URL is invalid.')} />
  }
  if (compound.isLoading) return <LoadingState label="Loading compound…" />
  if (compound.error) {
    return <ErrorState error={compound.error} onRetry={compound.reload} />
  }
  if (!compound.data) return null

  return (
    <div className="page-stack">
      <Link
        className="back-link"
        to={
          typeof compoundsListUrl === 'string' &&
          (compoundsListUrl === '/compounds' ||
            compoundsListUrl.startsWith('/compounds?'))
            ? compoundsListUrl
            : '/compounds'
        }
      >
        <ArrowLeft size={16} />
        All compounds
      </Link>
      <PageHeader
        eyebrow={`CIMS ${compound.data.cims_id}`}
        title={`${compound.data.name_prefix || ''}${compound.data.name}`}
        description={
          compound.data.cas_number
            ? `CAS ${compound.data.cas_number}`
            : 'No CAS number recorded'
        }
        actions={
          <>
            <StructureBadge status={compound.data.structure_status} />
            {isAdminRole(principal?.role) && (
              <button
                className="button button--secondary"
                type="button"
                onClick={() => setShowAddBottle((current) => !current)}
              >
                {showAddBottle ? <X size={16} /> : <PackagePlus size={16} />}
                {showAddBottle ? 'Close form' : 'Add bottle'}
              </button>
            )}
            <Link
              className="button button--secondary"
              to={`/structure-editor?cimsId=${compound.data.cims_id}`}
            >
              <Atom size={16} />
              Open in editor
            </Link>
          </>
        }
      />

      {showAddBottle && (
        <AddBottlePanel
          cimsId={cimsId}
          onAdded={() => {
            compound.reload()
            bottles.reload()
          }}
        />
      )}

      <section className="compound-overview">
        <div className="card structure-card">
          <CompoundStructure
            cimsId={compound.data.cims_id}
            status={compound.data.structure_status}
            size="large"
          />
        </div>
        <div className="card detail-card">
          <div className="detail-card__heading">
            <Dna size={20} />
            <h2>Catalogue record</h2>
          </div>
          <dl className="detail-grid">
            <div>
              <dt>CAS</dt>
              <dd>{compound.data.cas_number || '—'}</dd>
            </div>
            <div>
              <dt>EC / EG</dt>
              <dd>{compound.data.ec_number || '—'}</dd>
            </div>
            <div>
              <dt>REACH</dt>
              <dd>{compound.data.reach_number || '—'}</dd>
            </div>
            <div>
              <dt>Index number</dt>
              <dd>{compound.data.index_number || '—'}</dd>
            </div>
            <div>
              <dt>Molecular weight</dt>
              <dd>
                {formatMolecularWeight(compound.data.molecular_weight)}
              </dd>
            </div>
            <div>
              <dt>Molecular formula</dt>
              <dd>{compound.data.molecular_formula || '—'}</dd>
            </div>
            <div>
              <dt>Monoisotopic mass</dt>
              <dd>{compound.data.monoisotopic_mass || '—'}</dd>
            </div>
          </dl>
          {compound.data.internal_references && (
            <div className="detail-note">
              <span>Internal references</span>
              <p>{compound.data.internal_references}</p>
            </div>
          )}
          <div className="smiles-panels">
            <div>
              <span>Source SMILES</span>
              <code>{compound.data.source_smiles || 'Not supplied'}</code>
            </div>
            <div>
              <span>Canonical SMILES</span>
              <code>{compound.data.canonical_smiles || 'Not available'}</code>
            </div>
            {compound.data.inchikey && (
              <div>
                <span>InChIKey</span>
                <code>{compound.data.inchikey}</code>
              </div>
            )}
          </div>
          {compound.data.structure_parse_error && (
            <div className="detail-note detail-note--danger">
              <span>Structure note</span>
              <p>{compound.data.structure_parse_error}</p>
            </div>
          )}
        </div>
      </section>

      <section className="card table-card">
        <div className="card-section-heading">
          <div>
            <span className="eyebrow">Physical inventory</span>
            <h2>Bottles for this compound</h2>
          </div>
          <span className="metric-inline">
            <Boxes size={17} />
            {compound.data.bottle_count.toLocaleString()} bottles
          </span>
        </div>
        {bottles.isLoading ? (
          <LoadingState label="Loading bottles…" />
        ) : bottles.error ? (
          <ErrorState error={bottles.error} onRetry={bottles.reload} />
        ) : bottles.data?.items.length ? (
          <>
            <BottleTable bottles={bottles.data.items} showCompound={false} />
            <Pagination
              total={bottles.data.total}
              limit={bottles.data.limit}
              offset={bottles.data.offset}
              onChange={setOffset}
            />
          </>
        ) : (
          <EmptyState title="No bottles found">
            This compound is in the catalogue but has no live bottles.
          </EmptyState>
        )}
      </section>

      <div className="page-footnote">
        <ExternalLink size={14} aria-hidden="true" />
        Structure images are generated from the imported canonical SMILES.
      </div>
    </div>
  )
}
