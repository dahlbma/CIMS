import {
  Barcode,
  Boxes,
  FlaskConical,
  ScanLine,
  Tag,
  UserRoundCog,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { PageHeader } from '../components/PageHeader'
import { ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'

export function DataQualityPage() {
  const quality = useResource(() => api.dataQuality(), [])

  if (quality.isLoading) return <LoadingState label="Loading data quality…" />
  if (quality.error) {
    return <ErrorState error={quality.error} onRetry={quality.reload} />
  }
  if (!quality.data) return null
  const summary = quality.data.summary

  const cards = [
    {
      label: 'Missing barcodes',
      value: summary.missing_barcode,
      description: `${summary.staged_bottles} bottle rows remain staged in total.`,
      icon: Barcode,
      tone: 'amber',
      to: '/operations',
    },
    {
      label: 'Missing structures',
      value: summary.missing_structure,
      description: 'Compounds awaiting chemistry structure supplementation.',
      icon: FlaskConical,
      tone: 'blue',
      to: '/compounds',
    },
    {
      label: 'Storage barcode gaps',
      value: summary.no_storage_barcode,
      description: 'Storageid is used as the scanner label for these destinations.',
      icon: ScanLine,
      tone: 'violet',
    },
    {
      label: 'Unclassified bottles',
      value: summary.unclassified_location_type,
      description: 'Imported with no type and eligible for later assignment.',
      icon: Tag,
      tone: 'rose',
      to: '/bottles?unclassified=true',
    },
    {
      label: 'User aliases',
      value: summary.unresolved_user_aliases,
      description: 'Configured names differ from the CSV source spelling.',
      icon: UserRoundCog,
      tone: 'green',
    },
  ]

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="Import review"
        title="Data quality"
        description="Known gaps and reconciliation decisions from the current inventory import."
      />

      <section className="quality-grid">
        {cards.map(({ icon: Icon, ...card }) => {
          const content = (
            <>
              <div className={`quality-card__icon quality-card__icon--${card.tone}`}>
                <Icon size={20} />
              </div>
              <span>{card.label}</span>
              <strong>{card.value.toLocaleString()}</strong>
              <p>{card.description}</p>
            </>
          )
          return card.to ? (
            <Link key={card.label} className="card quality-card" to={card.to}>
              {content}
            </Link>
          ) : (
            <div key={card.label} className="card quality-card">
              {content}
            </div>
          )
        })}
      </section>

      <section className="card quality-note-card">
        <div className="quality-note-card__icon">
          <Boxes size={24} />
        </div>
        <div>
          <span className="eyebrow">Staging policy</span>
          <h2>Barcode is the materialization boundary</h2>
          <p>
            All {summary.missing_barcode} source rows without a barcode remain
            in staging. Bottles with barcodes were imported even when their
            location type remains NULL, so the application can classify them on
            a later qualifying move.
          </p>
        </div>
      </section>

      <section className="card table-card">
        <div className="card-section-heading">
          <div>
            <span className="eyebrow">Identity review</span>
            <h2>User aliases</h2>
          </div>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>User code</th>
                <th>Configured name</th>
                <th>CSV source name</th>
                <th>Review</th>
              </tr>
            </thead>
            <tbody>
              {quality.data.aliases.map((alias) => (
                <tr key={alias.code}>
                  <td className="mono">{alias.code}</td>
                  <td>{alias.configured_name}</td>
                  <td>{alias.source_names.join(', ')}</td>
                  <td>
                    <span className="badge badge--warning">
                      Alias retained
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
