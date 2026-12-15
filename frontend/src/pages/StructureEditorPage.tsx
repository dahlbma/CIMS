import {
  Beaker,
  Check,
  Clipboard,
  FileCode2,
  Link2,
  RefreshCw,
  Save,
  Search,
} from 'lucide-react'
import { useCallback, useState, type FormEvent } from 'react'
import type { Ketcher } from 'ketcher-core'
import {
  Link,
  useLocation,
  useNavigate,
  useSearchParams,
} from 'react-router-dom'
import { api } from '../api/client'
import type {
  Compound,
  StructureSearchMode,
  StructureSearchResponse,
} from '../api/types'
import { useAuth } from '../auth/context'
import { isAdminRole } from '../auth/roles'
import { CompoundStructure } from '../components/CompoundStructure'
import { LazyKetcherEditor } from '../components/LazyKetcherEditor'
import { PageHeader } from '../components/PageHeader'
import { Pagination } from '../components/Pagination'
import { ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'

const SEARCH_PAGE_SIZE = 25

type StructureSearchHistorySnapshot = {
  query: string
  molfile?: string
  mode: StructureSearchMode
  threshold: string
  offset: number
  result: StructureSearchResponse
}

type StructureEditorLocationState = {
  structureSearch?: StructureSearchHistorySnapshot
}

export function StructureEditorPage() {
  const { principal } = useAuth()
  const location = useLocation()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const restoredSearch = (
    location.state as StructureEditorLocationState | null
  )?.structureSearch
  const cimsId = searchParams.get('cimsId')
  const numericCimsId = cimsId ? Number(cimsId) : null
  const hasInvalidCimsId =
    cimsId !== null &&
    (!Number.isInteger(numericCimsId) || (numericCimsId ?? 0) <= 0)
  const restoredQuery =
    restoredSearch?.query ??
    restoredSearch?.result.query_canonical_smiles ??
    ''
  const [compoundInput, setCompoundInput] = useState(cimsId ?? '')
  const [ketcher, setKetcher] = useState<Ketcher | null>(null)
  const [editorError, setEditorError] = useState<string | null>(null)
  const [smiles, setSmiles] = useState(restoredQuery)
  const [restoredInitialStructure] = useState(
    restoredSearch?.molfile ??
      restoredSearch?.result.query_smarts ??
      (restoredQuery || null),
  )
  const [molfile, setMolfile] = useState('')
  const [isExporting, setIsExporting] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [copied, setCopied] = useState(false)
  const [saveMessage, setSaveMessage] = useState<string | null>(null)
  const [searchMode, setSearchMode] = useState<StructureSearchMode>(
    restoredSearch?.mode ?? 'SUBSTRUCTURE',
  )
  const [similarityThreshold, setSimilarityThreshold] = useState(
    restoredSearch?.threshold ?? '0.70',
  )
  const [searchResult, setSearchResult] =
    useState<StructureSearchResponse | null>(
      restoredSearch?.result ?? null,
    )
  const [searchQuery, setSearchQuery] = useState(
    restoredSearch?.query ?? '',
  )
  const [searchMolfile, setSearchMolfile] = useState(
    restoredSearch?.molfile ?? '',
  )
  const [searchOffset, setSearchOffset] = useState(
    restoredSearch?.offset ?? 0,
  )
  const [isSearching, setIsSearching] = useState(false)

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

  function replaceSearchHistory(
    snapshot: StructureSearchHistorySnapshot | null,
  ) {
    const currentState =
      location.state &&
      typeof location.state === 'object' &&
      !Array.isArray(location.state)
        ? { ...(location.state as Record<string, unknown>) }
        : {}
    if (snapshot) {
      currentState.structureSearch = snapshot
    } else {
      delete currentState.structureSearch
    }
    navigate(
      `${location.pathname}${location.search}`,
      {
        replace: true,
        state: Object.keys(currentState).length ? currentState : null,
      },
    )
  }

  async function exportStructure(): Promise<{
    smiles: string
    molfile: string
  } | null> {
    if (!ketcher) {
      setEditorError('The editor is still loading.')
      return null
    }
    setIsExporting(true)
    setEditorError(null)
    setSaveMessage(null)
    try {
      const nextSmiles = await ketcher.getSmiles()
      const nextMolfile = await ketcher.getMolfile('v2000')
      setSmiles(nextSmiles)
      setMolfile(nextMolfile)
      return { smiles: nextSmiles, molfile: nextMolfile }
    } catch (error) {
      setEditorError(
        error instanceof Error
          ? `Unable to export structure: ${error.message}`
          : 'Unable to export the structure.',
      )
      return null
    } finally {
      setIsExporting(false)
    }
  }

  async function readCurrentSmiles(): Promise<string | null> {
    if (!ketcher) {
      setEditorError('The editor is still loading.')
      return null
    }
    setIsExporting(true)
    setEditorError(null)
    setSaveMessage(null)
    try {
      const currentSmiles = await ketcher.getSmiles()
      setSmiles(currentSmiles)
      return currentSmiles
    } catch (error) {
      setEditorError(
        error instanceof Error
          ? `Unable to export SMILES: ${error.message}`
          : 'Unable to export SMILES.',
      )
      return null
    } finally {
      setIsExporting(false)
    }
  }

  async function saveStructure() {
    if (!selectedCompound) {
      setEditorError('Load a CIMS compound before saving a structure.')
      return
    }
    const currentSmiles = await readCurrentSmiles()
    if (!currentSmiles?.trim()) {
      setEditorError('Draw or load a structure before saving it.')
      return
    }
    setIsSaving(true)
    setEditorError(null)
    setSaveMessage(null)
    try {
      const saved = await api.saveCompoundStructure(
        selectedCompound.cims_id,
        currentSmiles,
      )
      setSaveMessage(
        `Saved canonical structure ${saved.canonical_smiles} to CIMS ${saved.cims_id}.`,
      )
      compound.reload()
    } catch (error) {
      setEditorError(
        error instanceof Error
          ? error.message
          : 'The structure could not be saved.',
      )
    } finally {
      setIsSaving(false)
    }
  }

  async function runStructureSearch(
    offset = 0,
    existingQuery?: string,
    existingMolfile?: string,
  ) {
    let query = existingQuery
    let queryMolfile = existingMolfile
    if (!query) {
      if (searchMode === 'SUBSTRUCTURE') {
        const current = await exportStructure()
        query = current?.smiles
        queryMolfile = current?.molfile
      } else {
        query = (await readCurrentSmiles()) ?? undefined
      }
    }
    if (!query?.trim()) {
      setEditorError('Draw or load a structure before searching.')
      return
    }
    setIsSearching(true)
    setEditorError(null)
    setSaveMessage(null)
    try {
      const result = await api.searchStructures({
        source_smiles: query,
        ...(searchMode === 'SUBSTRUCTURE' && queryMolfile
          ? { source_molfile: queryMolfile }
          : {}),
        mode: searchMode,
        threshold: Number(similarityThreshold),
        limit: SEARCH_PAGE_SIZE,
        offset,
      })
      setSearchQuery(query)
      setSearchMolfile(queryMolfile ?? '')
      setSearchOffset(offset)
      setSearchResult(result)
      replaceSearchHistory({
        query,
        ...(queryMolfile ? { molfile: queryMolfile } : {}),
        mode: searchMode,
        threshold: similarityThreshold,
        offset,
        result,
      })
    } catch (error) {
      setEditorError(
        error instanceof Error
          ? error.message
          : 'The structure search could not be completed.',
      )
    } finally {
      setIsSearching(false)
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
    restoredInitialStructure ??
    selectedCompound?.canonical_smiles ??
    selectedCompound?.source_smiles ??
    null

  return (
    <div className="page-stack structure-editor-page">
      <PageHeader
        eyebrow="Chemistry"
        title="Structure search"
        description="Draw, standardize, save and search chemical structures against the CIMS catalogue."
        actions={
          <>
            <button
              className="button button--secondary"
              type="button"
              onClick={() => void exportStructure()}
              disabled={!ketcher || isExporting}
            >
              <FileCode2 size={16} />
              {isExporting ? 'Reading structure…' : 'Read structure'}
            </button>
            {isAdminRole(principal?.role) && selectedCompound && (
              <button
                className="button button--primary"
                type="button"
                onClick={() => void saveStructure()}
                disabled={!ketcher || isExporting || isSaving}
              >
                <Save size={16} />
                {isSaving ? 'Saving…' : 'Save to CIMS'}
              </button>
            )}
          </>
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
      {saveMessage && (
        <div className="notice notice--success">
          <strong>Structure saved</strong>
          <span>{saveMessage}</span>
        </div>
      )}

      <section className="card editor-card">
        <LazyKetcherEditor
          initialStructure={initialStructure}
          onReady={onReady}
          onError={onEditorError}
        />
      </section>

      <section className="card structure-search-card">
        <div className="card-section-heading">
          <div className="heading-with-icon">
            <Link2 size={19} />
            <div>
              <span className="eyebrow">CIMS catalogue</span>
              <h2>Search by drawn structure</h2>
            </div>
          </div>
          {searchResult && (
            <span className="metric-inline">
              {searchResult.total.toLocaleString()} matches
            </span>
          )}
        </div>
        <form
          className="structure-search-controls"
          onSubmit={(event) => {
            event.preventDefault()
            void runStructureSearch()
          }}
        >
          <label className="field">
            <span>Search mode</span>
            <select
              value={searchMode}
              onChange={(event) => {
                setSearchMode(event.target.value as StructureSearchMode)
                setSearchResult(null)
                replaceSearchHistory(null)
              }}
            >
              <option value="EXACT">Exact canonical structure</option>
              <option value="SUBSTRUCTURE">Substructure</option>
              <option value="SIMILARITY">Morgan similarity</option>
            </select>
          </label>
          {searchMode === 'SIMILARITY' && (
            <label className="field">
              <span>Minimum Tanimoto similarity</span>
              <input
                type="number"
                min="0"
                max="1"
                step="0.01"
                value={similarityThreshold}
                onChange={(event) => {
                  setSimilarityThreshold(event.target.value)
                  setSearchResult(null)
                  replaceSearchHistory(null)
                }}
              />
            </label>
          )}
          <div className="structure-search-controls__action">
            <button
              className="button button--primary"
              type="submit"
              disabled={!ketcher || isExporting || isSearching}
            >
              <Search size={16} />
              {isSearching ? 'Searching…' : 'Search structures'}
            </button>
          </div>
          <p className="structure-search-controls__note">
            Substructure candidates are fingerprint-screened with RDKit and
            every retained hit is verified with an exact graph match. Query
            atoms such as “Any atom” are preserved from Ketcher.
          </p>
        </form>

        {searchResult && (
          <>
            <div className="structure-search-query">
              <span>{searchResult.mode.replace('_', ' ')}</span>
              <code>
                {searchResult.query_smarts ??
                  searchResult.query_canonical_smiles}
              </code>
            </div>
            {searchResult.items.length ? (
              <>
                <div className="table-scroll">
                  <table className="data-table structure-results-table">
                    <thead>
                      <tr>
                        <th>Structure</th>
                        <th>Compound</th>
                        <th>CAS</th>
                        <th>Score</th>
                        <th>Bottles</th>
                        <th aria-label="Open compound" />
                      </tr>
                    </thead>
                    <tbody>
                      {searchResult.items.map((result) => (
                        <tr key={result.cims_id}>
                          <td>
                            <CompoundStructure
                              cimsId={result.cims_id}
                              status={result.structure_status}
                            />
                          </td>
                          <td>
                            <Link
                              className="compound-title-link"
                              to={`/compounds/${result.cims_id}`}
                            >
                              {result.name}
                            </Link>
                            <span className="row-note mono">
                              CIMS {result.cims_id}
                            </span>
                          </td>
                          <td className="mono">
                            {result.cas_number || '—'}
                          </td>
                          <td>
                            {result.score === null
                              ? 'Exact'
                              : `${Math.round(result.score * 100)}%`}
                          </td>
                          <td>{result.bottle_count.toLocaleString()}</td>
                          <td>
                            <Link
                              className="table-action"
                              to={`/compounds/${result.cims_id}`}
                              aria-label={`Open ${result.name}`}
                            >
                              <Search size={15} />
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pagination
                  total={searchResult.total}
                  limit={searchResult.limit}
                  offset={searchOffset}
                  onChange={(nextOffset) =>
                    void runStructureSearch(
                      nextOffset,
                      searchQuery || searchResult.query_canonical_smiles,
                      searchMolfile,
                    )
                  }
                />
              </>
            ) : (
              <div className="structure-search-empty">
                No CIMS compounds matched this structure.
              </div>
            )}
          </>
        )}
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
