import { ArrowLeft, Atom, CheckCircle2 } from 'lucide-react'
import { useCallback, useState, type FormEvent } from 'react'
import type { Ketcher } from 'ketcher-core'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { Compound } from '../api/types'
import { useAuth } from '../auth/context'
import { isAdminRole } from '../auth/roles'
import { LazyKetcherEditor } from '../components/LazyKetcherEditor'
import { PageHeader } from '../components/PageHeader'
import { ErrorState } from '../components/States'
import { formatMolecularWeight } from '../utils/format'

type CompoundDraft = {
  name: string
  name_prefix: string
  cas_number: string
  ec_number: string
  reach_number: string
  index_number: string
  internal_references: string
}

const emptyDraft = (): CompoundDraft => ({
  name: '',
  name_prefix: '',
  cas_number: '',
  ec_number: '',
  reach_number: '',
  index_number: '',
  internal_references: '',
})

export function RegisterStructurePage() {
  const { principal } = useAuth()
  const [draft, setDraft] = useState<CompoundDraft>(emptyDraft)
  const [ketcher, setKetcher] = useState<Ketcher | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isRegistering, setIsRegistering] = useState(false)
  const [registered, setRegistered] = useState<Compound | null>(null)

  const onReady = useCallback((instance: Ketcher) => {
    setKetcher(instance)
  }, [])

  const onEditorError = useCallback((message: string) => {
    setError(message)
  }, [])

  if (!isAdminRole(principal?.role)) {
    return (
      <ErrorState
        error={
          new Error('Administrator role required to register structures.')
        }
      />
    )
  }

  function update<Key extends keyof CompoundDraft>(
    key: Key,
    value: CompoundDraft[Key],
  ) {
    setDraft((current) => ({ ...current, [key]: value }))
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!draft.name.trim()) {
      setError('Enter a compound name.')
      return
    }
    if (!ketcher) {
      setError('The structure editor is still loading.')
      return
    }
    setError(null)
    setIsRegistering(true)
    try {
      const sourceSmiles = await ketcher.getSmiles()
      if (!sourceSmiles.trim()) {
        throw new Error('Draw a chemical structure before registering it.')
      }
      const compound = await api.registerCompoundStructure({
        name: draft.name.trim(),
        name_prefix: draft.name_prefix.trim() || undefined,
        cas_number: draft.cas_number.trim() || undefined,
        ec_number: draft.ec_number.trim() || undefined,
        reach_number: draft.reach_number.trim() || undefined,
        index_number: draft.index_number.trim() || undefined,
        internal_references:
          draft.internal_references.trim() || undefined,
        source_smiles: sourceSmiles,
      })
      setRegistered(compound)
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : 'The structure could not be registered.',
      )
    } finally {
      setIsRegistering(false)
    }
  }

  return (
    <div className="page-stack structure-registration-page">
      <Link className="back-link" to="/compounds">
        <ArrowLeft size={16} />
        All compounds
      </Link>
      <PageHeader
        eyebrow="Catalogue"
        title="Register new structure"
        description="Draw a chemical structure, enter its catalogue details, and register it in CIMS."
      />

      <section className="card">
        <div className="card-section-heading">
          <div>
            <span className="eyebrow">Chemical editor</span>
            <h2>Draw structure</h2>
          </div>
        </div>
        <div className="editor-card">
          <LazyKetcherEditor
            onReady={onReady}
            onError={onEditorError}
          />
        </div>
      </section>

      <section className="card operation-card">
        <div className="card-section-heading">
          <div className="heading-with-icon">
            <Atom size={20} />
            <div>
              <span className="eyebrow">Compound record</span>
              <h2>Catalogue details</h2>
            </div>
          </div>
        </div>
        <form className="operation-form" onSubmit={submit}>
          <div className="operation-form-grid">
            <label className="field field--span-2">
              <span>Compound name</span>
              <input
                value={draft.name}
                onChange={(event) => update('name', event.target.value)}
                required
                disabled={Boolean(registered)}
              />
            </label>
            <label className="field">
              <span>Name prefix</span>
              <input
                value={draft.name_prefix}
                onChange={(event) =>
                  update('name_prefix', event.target.value)
                }
                disabled={Boolean(registered)}
              />
            </label>
            <label className="field">
              <span>CAS number</span>
              <input
                value={draft.cas_number}
                onChange={(event) =>
                  update('cas_number', event.target.value)
                }
                disabled={Boolean(registered)}
              />
            </label>
            <label className="field">
              <span>EC / EG number</span>
              <input
                value={draft.ec_number}
                onChange={(event) =>
                  update('ec_number', event.target.value)
                }
                disabled={Boolean(registered)}
              />
            </label>
            <label className="field">
              <span>REACH number</span>
              <input
                value={draft.reach_number}
                onChange={(event) =>
                  update('reach_number', event.target.value)
                }
                disabled={Boolean(registered)}
              />
            </label>
            <label className="field">
              <span>Index number</span>
              <input
                value={draft.index_number}
                onChange={(event) =>
                  update('index_number', event.target.value)
                }
                disabled={Boolean(registered)}
              />
            </label>
            <label className="field field--span-2">
              <span>Internal references</span>
              <input
                value={draft.internal_references}
                onChange={(event) =>
                  update('internal_references', event.target.value)
                }
                disabled={Boolean(registered)}
              />
            </label>
          </div>
          {error && <div className="form-error">{error}</div>}
          {registered && (
            <div className="operation-success">
              <CheckCircle2 size={18} />
              <span>
                Structure registered as CIMS {registered.cims_id}.{' '}
                {registered.molecular_formula && (
                  <>Formula {registered.molecular_formula}. </>
                )}
                {registered.molecular_weight && (
                  <>
                    Molecular weight{' '}
                    {formatMolecularWeight(registered.molecular_weight)}.{' '}
                  </>
                )}
                <Link to={`/compounds/${registered.cims_id}`}>
                  Open compound
                </Link>
              </span>
            </div>
          )}
          <p className="operation-panel__note">
            Molecular formula, molecular weight, monoisotopic mass, canonical
            SMILES, InChI and InChIKey are calculated automatically from the
            drawing.
          </p>
          <div className="operation-actions">
            <button
              className="button button--primary"
              type="submit"
              disabled={!ketcher || isRegistering || Boolean(registered)}
            >
              <Atom size={16} />
              {isRegistering ? 'Registering…' : 'Register structure'}
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}
