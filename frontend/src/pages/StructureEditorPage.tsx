import {
  Beaker,
  Check,
  Clipboard,
  FileCode2,
  RefreshCw,
  Search,
} from 'lucide-react'
import { useCallback, useState, type FormEvent } from 'react'
import type { Ketcher } from 'ketcher-core'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Compound } from '../api/types'
import { LazyKetcherEditor } from '../components/LazyKetcherEditor'
import { PageHeader } from '../components/PageHeader'
import { ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'

export function StructureEditorPage() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const cimsId = searchParams.get('cimsId')
  const numericCimsId = cimsId ? Number(cimsId) : null
  const hasInvalidCimsId =
    cimsId !== null &&
    (!Number.isInteger(numericCimsId) || (numericCimsId ?? 0) <= 0)
  const [compoundInput, setCompoundInput] = useState(cimsId ?? '')
  const [ketcher, setKetcher] = useState<Ketcher | null>(null)
  const [editorError, setEditorError] = useState<string | null>(null)
  const [smiles, setSmiles] = useState('')
  const [molfile, setMolfile] = useState('')
  const [isExporting, setIsExporting] = useState(false)
  const [copied, setCopied] = useState(false)

  const compound = useResource<Compound | null>(
    () =>
      numericCimsId && Number.isInteger(numericCimsId)
        ? api.compound(numericCimsId)
        : Promise.resolve(null),
    [numericCimsId],
  )

  const onReady = useCallback((instance: Ketcher) => {
    setKetcher(instance)
  }, [])

  const onEditorError = useCallback((message: string) => {
    setEditorError(message)
  }, [])

  function loadCompound(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = compoundInput.trim()
    if (!value || !Number.isInteger(Number(value)) || Number(value) <= 0) {
      setEditorError('Enter a positive numeric CIMS ID.')
      return
    }
    navigate(`/structure-editor?cimsId=${Number(value)}`)
  }

  async function exportStructure() {
    if (!ketcher) {
      setEditorError('The editor is still loading.')
      return
    }
    setIsExporting(true)
    setEditorError(null)
    try {
      const nextSmiles = await ketcher.getSmiles()
      const nextMolfile = await ketcher.getMolfile('v2000')
      setSmiles(nextSmiles)
      setMolfile(nextMolfile)
    } catch (error) {
      setEditorError(
        error instanceof Error
          ? `Unable to export structure: ${error.message}`
          : 'Unable to export the structure.',
      )
    } finally {
      setIsExporting(false)
    }
  }

  async function copySmiles() {
    if (!smiles) return
    try {
      await navigator.clipboard.writeText(smiles)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1_500)
    } catch {
      setEditorError('The browser did not allow copying to the clipboard.')
    }
  }

  if (hasInvalidCimsId) {
    return <ErrorState error={new Error('The CIMS ID in this URL is invalid.')} />
  }
  if (compound.isLoading) {
    return <LoadingState label="Loading compound structure…" />
  }
  if (compound.error) {
    return (
      <ErrorState error={compound.error} onRetry={compound.reload} />
    )
  }

  const selectedCompound = compound.data
  const initialStructure =
    selectedCompound?.canonical_smiles ??
    selectedCompound?.source_smiles ??
    null

  return (
    <div className="page-stack structure-editor-page">
      <PageHeader
        eyebrow="Chemistry"
        title="Structure editor"
        description="Draw a molecule or open an existing compound. This view exports structures locally; substructure search is intentionally not enabled yet."
        actions={
          <button
            className="button button--primary"
            type="button"
            onClick={() => void exportStructure()}
            disabled={!ketcher || isExporting}
          >
            <FileCode2 size={16} />
            {isExporting ? 'Reading structure…' : 'Read structure'}
          </button>
        }
      />

      <section className="card editor-load-card">
        <form className="editor-load-form" onSubmit={loadCompound}>
          <label className="field">
            <span>Load existing compound by CIMS ID</span>
            <input
              inputMode="numeric"
              value={compoundInput}
              onChange={(event) => setCompoundInput(event.target.value)}
              placeholder="e.g. 23"
            />
          </label>
          <button className="button button--secondary" type="submit">
            <Search size={16} />
            Load compound
          </button>
          {selectedCompound && (
            <div className="editor-compound-context">
              <Beaker size={18} />
              <div>
                <strong>{selectedCompound.name}</strong>
                <span>
                  CIMS {selectedCompound.cims_id}
                  {selectedCompound.cas_number
                    ? ` · CAS ${selectedCompound.cas_number}`
                    : ''}
                </span>
              </div>
            </div>
          )}
          {selectedCompound && !initialStructure && (
            <div className="inline-warning">
              This compound has no SMILES. The editor opened blank.
            </div>
          )}
        </form>
      </section>

      {editorError && (
        <div className="notice notice--warning">
          <strong>Editor message</strong>
          <span>{editorError}</span>
        </div>
      )}

      <section className="card editor-card">
        <LazyKetcherEditor
          initialStructure={initialStructure}
          onReady={onReady}
          onError={onEditorError}
        />
      </section>

      <section className="editor-export-grid">
        <article className="card editor-output-card">
          <div className="card-section-heading card-section-heading--compact">
            <div className="heading-with-icon">
              <Beaker size={18} />
              <h2>SMILES</h2>
            </div>
            <button
              className="button button--quiet button--small"
              type="button"
              disabled={!smiles}
              onClick={() => void copySmiles()}
            >
              {copied ? <Check size={15} /> : <Clipboard size={15} />}
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
          <code className="editor-output">
            {smiles || 'Use “Read structure” to export SMILES.'}
          </code>
        </article>

        <article className="card editor-output-card">
          <div className="card-section-heading card-section-heading--compact">
            <div className="heading-with-icon">
              <FileCode2 size={18} />
              <h2>Molfile</h2>
            </div>
            <button
              className="button button--quiet button--small"
              type="button"
              onClick={() => void exportStructure()}
              disabled={!ketcher || isExporting}
            >
              <RefreshCw size={15} />
              Refresh
            </button>
          </div>
          <pre className="editor-output editor-output--molfile">
            {molfile || 'Use “Read structure” to export a Molfile.'}
          </pre>
        </article>
      </section>
    </div>
  )
}
