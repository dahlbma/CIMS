import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import {
  MemoryRouter,
  Route,
  Routes,
  useNavigate,
} from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { Compound } from '../api/types'
import { AuthContext } from '../auth/context'
import { CompoundsPage } from './CompoundsPage'
import { renderRoute } from '../test/render'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      compounds: vi.fn(),
    },
  }
})

const mockedCompounds = vi.mocked(api.compounds)

const compound: Compound = {
  cims_id: 321,
  name_prefix: null,
  name: 'Test compound',
  cas_number: '100-00-0',
  ec_number: null,
  reach_number: null,
  index_number: null,
  internal_references: null,
  molecular_formula: null,
  molecular_weight: '180.156000',
  monoisotopic_mass: null,
  bottle_count: 2,
  bottle_locations: [
    {
      bottle_id: 'B08720',
      sub_location_name: 'L04|16c',
    },
    {
      bottle_id: 'B08721',
      sub_location_name: 'L04|23',
    },
  ],
  structure_status: 'MISSING',
  source_smiles: null,
  canonical_smiles: null,
  inchikey: null,
  structure_parse_error: null,
  structure_image_url: null,
  is_active: true,
  created_at: '2026-12-01T00:00:00',
  updated_at: '2026-12-01T00:00:00',
}

describe('CompoundsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedCompounds.mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
    })
  })

  it('submits a compound search and resets paging', async () => {
    renderCompoundsPage('ADMIN')
    fireEvent.change(screen.getByPlaceholderText('Name, CAS or CIMS ID'), {
      target: { value: '354' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))

    await screen.findByText('No compounds matched')
    expect(mockedCompounds).toHaveBeenLastCalledWith(
      25,
      0,
      '354',
      undefined,
    )
  })

  it('shows MW and toggles server-side sorting descending then ascending', async () => {
    mockedCompounds.mockResolvedValue({
      items: [compound],
      total: 1,
      limit: 25,
      offset: 0,
    })

    renderCompoundsPage('ADMIN')

    expect(await screen.findByText('180.16')).toBeInTheDocument()
    let mwHeader = screen.getByRole('columnheader', { name: /MW/ })
    expect(mwHeader).toHaveAttribute('aria-sort', 'none')

    fireEvent.click(
      within(mwHeader).getByRole('button', {
        name: 'Sort MW from high to low',
      }),
    )
    await waitFor(() =>
      expect(mockedCompounds).toHaveBeenLastCalledWith(
        25,
        0,
        undefined,
        'desc',
      ),
    )
    mwHeader = await screen.findByRole('columnheader', { name: /MW/ })
    expect(mwHeader).toHaveAttribute('aria-sort', 'descending')

    fireEvent.click(
      within(mwHeader).getByRole('button', {
        name: 'Sort MW from low to high',
      }),
    )
    await waitFor(() =>
      expect(mockedCompounds).toHaveBeenLastCalledWith(
        25,
        0,
        undefined,
        'asc',
      ),
    )
    mwHeader = await screen.findByRole('columnheader', { name: /MW/ })
    expect(mwHeader).toHaveAttribute('aria-sort', 'ascending')
  })

  it('joins the compound prefix to the displayed name', async () => {
    mockedCompounds.mockResolvedValue({
      items: [
        {
          ...compound,
          name_prefix: 'L-',
          name: 'Cysteine hydrochloride monohydrate',
        },
      ],
      total: 1,
      limit: 25,
      offset: 0,
    })

    renderCompoundsPage('READER')

    expect(
      await screen.findByRole('link', {
        name: 'L-Cysteine hydrochloride monohydrate',
      }),
    ).toHaveAttribute('href', '/compounds/321')
    expect(screen.queryByText(/^Prefix:/)).not.toBeInTheDocument()
  })

  it('replaces bottle count and structure columns with bottle locations', async () => {
    mockedCompounds.mockResolvedValue({
      items: [compound],
      total: 1,
      limit: 25,
      offset: 0,
    })

    renderCompoundsPage('READER')

    expect(
      await screen.findByRole('columnheader', { name: 'Bottle locations' }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('columnheader', { name: 'Structure data' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('columnheader', { name: 'Bottles' }),
    ).not.toBeInTheDocument()
    const row = screen.getByRole('link', { name: 'Test compound' }).closest('tr')
    if (!row) throw new Error('Compound row was not rendered.')
    expect(row).toHaveTextContent(
      'B08720 L04|16c, B08721 L04|23',
    )
    expect(
      within(row).getByRole('link', { name: 'B08720' }),
    ).toHaveAttribute('href', '/bottles/B08720')
  })

  it('restores an applied search after returning from a result', async () => {
    mockedCompounds.mockImplementation(
      async (_limit, _offset, search) => ({
        items:
          search === 'piperazine'
            ? [{ ...compound, name: 'Piperazine derivative' }]
            : [],
        total: search === 'piperazine' ? 1 : 0,
        limit: 25,
        offset: 0,
      }),
    )

    render(
      <AuthContext.Provider
        value={{
          principal: { user_code: 'test-user', role: 'READER' },
          isCheckingSession: false,
          signIn: vi.fn(),
          signOut: vi.fn(),
        }}
      >
        <MemoryRouter initialEntries={['/compounds']}>
          <Routes>
            <Route path="/compounds" element={<CompoundsPage />} />
            <Route
              path="/compounds/:cimsId"
              element={<CompoundDestination />}
            />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    fireEvent.change(screen.getByPlaceholderText('Name, CAS or CIMS ID'), {
      target: { value: 'piperazine' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    fireEvent.click(
      await screen.findByRole('link', { name: 'Piperazine derivative' }),
    )

    expect(await screen.findByText('Compound destination')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Browser back' }))

    expect(
      await screen.findByRole('link', { name: 'Piperazine derivative' }),
    ).toBeInTheDocument()
    expect(screen.getByPlaceholderText('Name, CAS or CIMS ID')).toHaveValue(
      'piperazine',
    )
    expect(mockedCompounds).toHaveBeenLastCalledWith(
      25,
      0,
      'piperazine',
      undefined,
    )
  })

  it('offers structure registration to administrators', async () => {
    renderCompoundsPage('ADMIN')

    expect(
      await screen.findByRole('link', {
        name: 'Register new structure',
      }),
    ).toHaveAttribute('href', '/compounds/new')
  })
})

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

function renderCompoundsPage(role: 'READER' | 'ADMIN') {
  return renderRoute(
    <AuthContext.Provider
      value={{
        principal: { user_code: 'test-user', role },
        isCheckingSession: false,
        signIn: vi.fn(),
        signOut: vi.fn(),
      }}
    >
      <CompoundsPage />
    </AuthContext.Provider>,
    '/compounds',
  )
}
