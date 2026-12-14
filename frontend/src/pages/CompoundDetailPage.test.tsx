import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '../api/client'
import { AuthContext } from '../auth/context'
import { CompoundDetailPage } from './CompoundDetailPage'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      compound: vi.fn(),
      compoundBottles: vi.fn(),
      structureImage: vi.fn(),
    },
  }
})

describe('CompoundDetailPage structures', () => {
  beforeEach(() => {
    vi.mocked(api.compound).mockResolvedValue({
      cims_id: 23,
      name_prefix: 'trans-',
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
      structure_status: 'VALID',
      source_smiles: 'O=CCCCC=O',
      canonical_smiles: 'O=CCCCC=O',
      inchikey: 'SXRSQZLOMIGNAQ-UHFFFAOYSA-N',
      structure_parse_error: null,
      structure_image_url: '/api/compounds/23/structure.svg',
      is_active: true,
      created_at: '2026-12-08T00:00:00',
      updated_at: '2026-12-08T00:00:00',
    })
    vi.mocked(api.compoundBottles).mockResolvedValue({
      items: [],
      total: 0,
      limit: 50,
      offset: 0,
    })
    vi.mocked(api.structureImage).mockResolvedValue(
      new Blob(['<svg xmlns="http://www.w3.org/2000/svg"></svg>'], {
        type: 'image/svg+xml',
      }),
    )
    vi.stubGlobal('URL', {
      ...URL,
      createObjectURL: vi.fn(() => 'blob:structure'),
      revokeObjectURL: vi.fn(),
    })
  })

  it('shows source and canonical SMILES with the rendered image', async () => {
    render(
      <AuthContext.Provider
        value={{
          principal: { user_code: 'reader', role: 'READER' },
          isCheckingSession: false,
          signIn: vi.fn(),
          signOut: vi.fn(),
        }}
      >
        <MemoryRouter
          initialEntries={[
            {
              pathname: '/compounds/23',
              state: {
                compoundsListUrl:
                  '/compounds?search=piperazine&molecular_weight_order=asc&offset=25',
              },
            },
          ]}
        >
          <Routes>
            <Route
              path="/compounds/:cimsId"
              element={<CompoundDetailPage />}
            />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    expect(await screen.findByText('Source SMILES')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'trans-Glutaraldehyde' }),
    ).toBeInTheDocument()
    expect(
      screen.queryByText('Name prefix', { selector: 'dt' }),
    ).not.toBeInTheDocument()
    expect(screen.getByText('Canonical SMILES')).toBeInTheDocument()
    expect(screen.getByText('C5H8O2')).toBeInTheDocument()
    expect(screen.getByText('100.12')).toBeInTheDocument()
    expect(screen.getByText('100.052429')).toBeInTheDocument()
    expect(screen.getAllByText('O=CCCCC=O')).toHaveLength(2)
    expect(screen.getByRole('link', { name: 'Open in editor' })).toHaveAttribute(
      'href',
      '/structure-editor?cimsId=23',
    )
    expect(screen.getByRole('link', { name: 'All compounds' })).toHaveAttribute(
      'href',
      '/compounds?search=piperazine&molecular_weight_order=asc&offset=25',
    )
    expect(
      await screen.findByAltText('Structure for CIMS 23'),
    ).toHaveAttribute('src', 'blob:structure')
  })
})
