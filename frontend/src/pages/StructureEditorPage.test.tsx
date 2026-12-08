import { act, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '../api/client'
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

describe('StructureEditorPage', () => {
  beforeEach(() => {
    vi.mocked(api.compound).mockReset()
    editorMock.getSmiles.mockReset()
    editorMock.getMolfile.mockReset()
  })

  it('loads a compound canonical SMILES and exports editable formats', async () => {
    vi.mocked(api.compound).mockResolvedValue({
      cims_id: 23,
      name_prefix: null,
      name: 'Glutaraldehyde',
      cas_number: '111-30-8',
      ec_number: '203-856-5',
      reach_number: null,
      index_number: null,
      internal_references: null,
      molecular_weight: '100.115822',
      bottle_count: 4,
      structure_status: 'VALID',
      source_smiles: 'O=CCCCC=O source',
      canonical_smiles: 'O=CCCCC=O',
      inchikey: 'SXRSQZLOMIGNAQ-UHFFFAOYSA-N',
      structure_parse_error: null,
      structure_image_url: '/api/compounds/23/structure.svg',
      is_active: true,
      created_at: '2026-12-08T00:00:00',
      updated_at: '2026-12-08T00:00:00',
    })
    let resolveSmiles: (smiles: string) => void = () => undefined
    editorMock.getSmiles.mockImplementation(
      () =>
        new Promise<string>((resolve) => {
          resolveSmiles = resolve
        }),
    )
    editorMock.getMolfile.mockResolvedValue('Ketcher\n\n\n  0  0  0  0')

    render(
      <MemoryRouter initialEntries={['/structure-editor?cimsId=23']}>
        <Routes>
          <Route
            path="/structure-editor"
            element={<StructureEditorPage />}
          />
        </Routes>
      </MemoryRouter>,
    )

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
    render(
      <MemoryRouter initialEntries={['/structure-editor']}>
        <Routes>
          <Route
            path="/structure-editor"
            element={<StructureEditorPage />}
          />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByTestId('initial-structure')).toHaveTextContent(
      'blank',
    )
    expect(api.compound).not.toHaveBeenCalled()
  })
})
