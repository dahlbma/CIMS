import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../api/client'
import { AuthContext } from '../auth/context'
import { RegisterStructurePage } from './RegisterStructurePage'

const editorMock = vi.hoisted(() => ({
  getSmiles: vi.fn(),
}))

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      registerCompoundStructure: vi.fn(),
    },
  }
})

vi.mock('../components/LazyKetcherEditor', () => ({
  LazyKetcherEditor: ({
    onReady,
  }: {
    onReady: (ketcher: typeof editorMock) => void
  }) => (
    <button type="button" onClick={() => onReady(editorMock)}>
      Initialize editor
    </button>
  ),
}))

function renderPage() {
  return render(
    <AuthContext.Provider
      value={{
        principal: { user_code: 'admin', role: 'ADMIN' },
        isCheckingSession: false,
        signIn: vi.fn(),
        signOut: vi.fn(),
      }}
    >
      <MemoryRouter>
        <RegisterStructurePage />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('RegisterStructurePage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    editorMock.getSmiles.mockResolvedValue('CCN')
    vi.mocked(api.registerCompoundStructure).mockResolvedValue({
      cims_id: 501,
      name_prefix: null,
      name: 'Ethylamine',
      cas_number: '75-04-7',
      ec_number: null,
      reach_number: null,
      index_number: null,
      internal_references: null,
      molecular_formula: 'C2H7N',
      molecular_weight: '45.085000',
      monoisotopic_mass: '45.057849224',
      bottle_count: 0,
      bottle_locations: [],
      structure_status: 'VALID',
      source_smiles: 'CCN',
      canonical_smiles: 'CCN',
      inchikey: 'QUSNBJAOOMFDIB-UHFFFAOYSA-N',
      structure_parse_error: null,
      structure_image_url: '/api/compounds/501/structure.svg',
      is_active: true,
      created_at: '2026-12-14T09:00:00',
      updated_at: '2026-12-14T09:00:00',
    })
  })

  it('registers the drawn structure with compound details', async () => {
    renderPage()

    fireEvent.click(screen.getByRole('button', { name: 'Initialize editor' }))
    expect(
      screen.queryByLabelText('Molecular weight'),
    ).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Compound name'), {
      target: { value: ' Ethylamine ' },
    })
    fireEvent.change(screen.getByLabelText('CAS number'), {
      target: { value: '75-04-7' },
    })
    fireEvent.click(
      screen.getByRole('button', { name: 'Register structure' }),
    )

    await waitFor(() =>
      expect(api.registerCompoundStructure).toHaveBeenCalledWith({
        name: 'Ethylamine',
        cas_number: '75-04-7',
        source_smiles: 'CCN',
      }),
    )
    expect(
      await screen.findByRole('link', { name: 'Open compound' }),
    ).toHaveAttribute('href', '/compounds/501')
    expect(screen.getByText(/Formula C2H7N/)).toBeInTheDocument()
    expect(screen.getByText(/Molecular weight 45\.09/)).toBeInTheDocument()
  })

  it('shows the existing compound when the structure is already present', async () => {
    vi.mocked(api.registerCompoundStructure).mockRejectedValue(
      new ApiError(
        409,
        'This structure is already registered as CIMS 500.',
      ),
    )
    renderPage()

    fireEvent.click(screen.getByRole('button', { name: 'Initialize editor' }))
    fireEvent.change(screen.getByLabelText('Compound name'), {
      target: { value: 'Duplicate structure' },
    })
    fireEvent.click(
      screen.getByRole('button', { name: 'Register structure' }),
    )

    expect(
      await screen.findByText(
        'This structure is already registered as CIMS 500.',
      ),
    ).toBeInTheDocument()
    expect(api.registerCompoundStructure).toHaveBeenCalledOnce()
  })
})
