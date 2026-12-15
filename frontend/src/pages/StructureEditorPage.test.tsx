import { act, fireEvent, render, screen } from '@testing-library/react'
import {
  MemoryRouter,
  Route,
  Routes,
  useNavigate,
} from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '../api/client'
import { AuthContext } from '../auth/context'
import { StructureEditorPage } from './StructureEditorPage'

const editorMock = vi.hoisted(() => ({
  getSmiles: vi.fn(),
  getMolfile: vi.fn(),
}))

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      compound: vi.fn(),
      saveCompoundStructure: vi.fn(),
      searchStructures: vi.fn(),
    },
  }
})

vi.mock('../components/LazyKetcherEditor', () => ({
  LazyKetcherEditor: ({
    initialStructure,
    onReady,
  }: {
    initialStructure?: string | null
    onReady: (ketcher: typeof editorMock) => void
  }) => (
    <div>
      <span data-testid="initial-structure">
        {initialStructure ?? 'blank'}
      </span>
      <button type="button" onClick={() => onReady(editorMock)}>
        Initialize editor
      </button>
    </div>
  ),
}))

const compound = {
  cims_id: 23,
  name_prefix: null,
  name: 'Glutaraldehyde',
  cas_number: '111-30-8',
  ec_number: '203-856-5',
  reach_number: null,
  index_number: null,
  internal_references: null,
  molecular_formula: 'C5H8O2',
  molecular_weight: '100.115822',
  monoisotopic_mass: '100.052429',
  bottle_count: 4,
  bottle_locations: [],
  structure_status: 'VALID' as const,
  source_smiles: 'O=CCCCC=O source',
  canonical_smiles: 'O=CCCCC=O',
  inchikey: 'SXRSQZLOMIGNAQ-UHFFFAOYSA-N',
  structure_parse_error: null,
  structure_image_url: '/api/compounds/23/structure.svg',
  is_active: true,
  created_at: '2026-12-08T00:00:00',
  updated_at: '2026-12-08T00:00:00',
}

function renderEditor(path: string) {
  return render(
    <AuthContext.Provider
      value={{
        principal: { user_code: 'admin', role: 'ADMIN' },
        isCheckingSession: false,
        signIn: vi.fn(),
        signOut: vi.fn(),
      }}
    >
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route
            path="/structure-editor"
            element={<StructureEditorPage />}
          />
          <Route
            path="/compounds/:cimsId"
            element={<CompoundDestination />}
          />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

function CompoundDestination() {
  const navigate = useNavigate()
  return (
    <div>
      <span>Compound destination</span>
      <button type="button" onClick={() => navigate(-1)}>
        Browser back
      </button>
    </div>
  )
}

describe('StructureEditorPage', () => {
  beforeEach(() => {
    vi.mocked(api.compound).mockReset()
    vi.mocked(api.saveCompoundStructure).mockReset()
    vi.mocked(api.searchStructures).mockReset()
    editorMock.getSmiles.mockReset()
    editorMock.getMolfile.mockReset()
    editorMock.getMolfile.mockResolvedValue('Ketcher\n\n\n  0  0  0  0')
    vi.mocked(api.searchStructures).mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
      mode: 'SUBSTRUCTURE',
      query_canonical_smiles: 'O=CCCCC=O',
      threshold: 0.7,
    })
  })

  it('loads a compound canonical SMILES and exports editable formats', async () => {
    vi.mocked(api.compound).mockResolvedValue(compound)
    let resolveSmiles: (smiles: string) => void = () => undefined
    editorMock.getSmiles.mockImplementation(
      () =>
        new Promise<string>((resolve) => {
          resolveSmiles = resolve
        }),
    )
    editorMock.getMolfile.mockResolvedValue('Ketcher\n\n\n  0  0  0  0')

    renderEditor('/structure-editor?cimsId=23')

    expect(await screen.findByText('Glutaraldehyde')).toBeInTheDocument()
    expect(screen.getByTestId('initial-structure')).toHaveTextContent(
      'O=CCCCC=O',
    )

    fireEvent.click(screen.getByRole('button', { name: 'Initialize editor' }))
    fireEvent.click(screen.getByRole('button', { name: 'Read structure' }))

    expect(editorMock.getMolfile).not.toHaveBeenCalled()
    await act(async () => {
      resolveSmiles('O=CCCCC=O')
    })

    expect(await screen.findByText(/Ketcher\s+0\s+0/)).toBeInTheDocument()
    expect(editorMock.getSmiles).toHaveBeenCalledOnce()
    expect(editorMock.getMolfile).toHaveBeenCalledWith('v2000')
  })

  it('opens a blank editor without a CIMS ID', async () => {
    renderEditor('/structure-editor')

    expect(await screen.findByTestId('initial-structure')).toHaveTextContent(
      'blank',
    )
    expect(api.compound).not.toHaveBeenCalled()
  })

  it('places structure search before the exported formats', async () => {
    renderEditor('/structure-editor')

    const searchAction = await screen.findByRole('button', {
      name: 'Search structures',
    })
    const smilesHeading = screen.getByRole('heading', { name: 'SMILES' })
    const molfileHeading = screen.getByRole('heading', { name: 'Molfile' })

    expect(
      searchAction.compareDocumentPosition(smilesHeading) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).not.toBe(0)
    expect(
      searchAction.compareDocumentPosition(molfileHeading) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).not.toBe(0)
  })

  it('standardizes, saves and searches the current editor structure', async () => {
    vi.mocked(api.compound).mockResolvedValue(compound)
    vi.mocked(api.saveCompoundStructure).mockResolvedValue({
      ...compound,
      source_smiles: 'O=CCCCC=O',
      canonical_smiles: 'O=CCCCC=O',
    })
    editorMock.getSmiles.mockResolvedValue('O=CCCCC=O')
    editorMock.getMolfile.mockResolvedValue('Ketcher\n\n\n  0  0  0  0')

    renderEditor('/structure-editor?cimsId=23')

    await screen.findByText('Glutaraldehyde')
    fireEvent.click(screen.getByRole('button', { name: 'Initialize editor' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save to CIMS' }))

    expect(await screen.findByText(/Saved canonical structure/)).toBeInTheDocument()
    expect(api.saveCompoundStructure).toHaveBeenCalledWith(
      23,
      'O=CCCCC=O',
    )

    fireEvent.click(
      screen.getByRole('button', { name: 'Search structures' }),
    )
    expect(
      await screen.findByText('No CIMS compounds matched this structure.'),
    ).toBeInTheDocument()
    expect(api.searchStructures).toHaveBeenCalledWith({
      source_smiles: 'O=CCCCC=O',
      source_molfile: 'Ketcher\n\n\n  0  0  0  0',
      mode: 'SUBSTRUCTURE',
      threshold: 0.7,
      limit: 25,
      offset: 0,
    })
  })

  it('restores structure search results after browser back', async () => {
    const resultCompound = {
      ...compound,
      cims_id: 24,
      name: 'Search result compound',
      structure_status: 'MISSING' as const,
    }
    vi.mocked(api.searchStructures).mockResolvedValue({
      items: [{ ...resultCompound, score: 1 }],
      total: 1,
      limit: 25,
      offset: 0,
      mode: 'SUBSTRUCTURE',
      query_canonical_smiles: 'O=CCCCC=O',
      threshold: 0.7,
    })
    editorMock.getSmiles.mockResolvedValue('O=CCCCC=O')

    renderEditor('/structure-editor')

    await screen.findByTestId('initial-structure')
    fireEvent.click(screen.getByRole('button', { name: 'Initialize editor' }))
    fireEvent.click(
      screen.getByRole('button', { name: 'Search structures' }),
    )
    fireEvent.click(
      await screen.findByRole('link', { name: 'Search result compound' }),
    )

    expect(await screen.findByText('Compound destination')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Browser back' }))

    expect(
      await screen.findByRole('link', { name: 'Search result compound' }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('initial-structure')).toHaveTextContent(
      /Ketcher\s+0\s+0/,
    )
    expect(api.searchStructures).toHaveBeenCalledOnce()
  })

  it('submits Ketcher query atoms through a Molfile', async () => {
    const sourceMolfile = `Ketcher

  3  2  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.5000    0.0000    0.0000 A   0  0  0  0  0  0  0  0  0  0  0  0
    3.0000    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0  0  0  0
  2  3  1  0  0  0  0
M  END
`
    editorMock.getSmiles.mockResolvedValue('C*O')
    editorMock.getMolfile.mockResolvedValue(sourceMolfile)

    renderEditor('/structure-editor')

    await screen.findByTestId('initial-structure')
    fireEvent.click(screen.getByRole('button', { name: 'Initialize editor' }))
    fireEvent.click(
      screen.getByRole('button', { name: 'Search structures' }),
    )

    expect(
      await screen.findByText('No CIMS compounds matched this structure.'),
    ).toBeInTheDocument()
    expect(api.searchStructures).toHaveBeenCalledWith({
      source_smiles: 'C*O',
      source_molfile: sourceMolfile,
      mode: 'SUBSTRUCTURE',
      threshold: 0.7,
      limit: 25,
      offset: 0,
    })
  })
})
