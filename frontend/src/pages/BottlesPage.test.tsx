import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import {
  MemoryRouter,
  Route,
  Routes,
  useNavigate,
} from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { Bottle } from '../api/types'
import { BottlesPage } from './BottlesPage'
import { renderRoute } from '../test/render'

const NativeURL = URL

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      bottles: vi.fn(),
      bottleFilterOptions: vi.fn(),
      locationTypes: vi.fn(),
      allLocations: vi.fn(),
      allSubLocations: vi.fn(),
      structureImage: vi.fn(),
    },
  }
})

const mockedBottles = vi.mocked(api.bottles)

const checkedOutBottle: Bottle = {
  bottle_id: 'B2147',
  created_by_user_code: 'admin',
  cims_id: 321,
  compound_name: 'Test compound',
  structure_status: 'VALID',
  inventory_registration_id: 1,
  sub_location_id: 20,
  sub_location_name: 'Bengtsson, Christoffer',
  sub_location_kind: 'USER',
  sub_location_barcode: 'r2147',
  sub_location_scanner_label: 'r2147',
  location_type: 'FRIDGE',
  quantity_value: '10',
  quantity_unit: 'g',
  normalized_quantity_value: '0.01',
  normalized_quantity_unit: 'kg',
  item_count: 1,
  supplier_id: 2,
  supplier_name: 'Merck',
  purchaser_reference: null,
  article_number: null,
  concentration: null,
  package_size: null,
  package_unit: null,
  quality: null,
  batch_number: null,
  expiry_raw: null,
  expiry_date: null,
  free_text: null,
  import_country: null,
  status: 'CHECKED_OUT',
  is_placeholder_id: false,
  discarded_at: null,
  discard_reason: null,
  location_id: 10,
  location_name: 'Users CIMS',
  user_code: 'r2147',
  source_year: 2026,
  source_inventory_id: 1,
  department_id: 1,
  department_name: 'CBCS',
  registration_local_name: null,
  registration_comment: null,
  created_at: '2026-12-01T00:00:00',
  updated_at: '2026-12-01T00:00:00',
}

describe('BottlesPage', () => {
  beforeEach(() => {
    vi.mocked(api.structureImage).mockResolvedValue(
      new Blob(['<svg xmlns="http://www.w3.org/2000/svg"></svg>'], {
        type: 'image/svg+xml',
      }),
    )
    vi.stubGlobal(
      'URL',
      class extends NativeURL {
        static createObjectURL = vi.fn(() => 'blob:bottle-structure')
        static revokeObjectURL = vi.fn()
      },
    )
    mockedBottles.mockResolvedValue({
      items: [],
      total: 0,
      limit: 50,
      offset: 0,
    })
    vi.mocked(api.bottleFilterOptions).mockResolvedValue({
      departments: [{ id: 1, source_org_id: 727, name: 'CBCS', business_area: null }],
      suppliers: [{ id: 2, source_supplier_id: 3742, name: 'Merck' }],
      units: ['g', 'ml'],
    })
    vi.mocked(api.locationTypes).mockResolvedValue([
      {
        code: 'FRIDGE',
        display_name: 'Fridge',
        source_label_sv: 'Kyl',
        is_active: true,
      },
    ])
    vi.mocked(api.allLocations).mockResolvedValue([
      {
        id: 10,
        department_id: 1,
        source_room_id: 3382,
        source_room_barcode: 'r6443',
        name: 'A5300',
        room_database: 'kikem',
        directory_path: null,
        property_name: null,
        building: null,
        floor: null,
        kind: 'ROOM',
        is_active: true,
      },
    ])
    vi.mocked(api.allSubLocations).mockResolvedValue([
      {
        id: 20,
        location_id: 10,
        name: 'Chemistry fridge',
        kind: 'STORAGE',
        source_storage_id: 8685,
        source_room_id: null,
        barcode: 'r6025',
        user_code: null,
        scanner_label: 'r6025',
        accepted_location_types: ['FRIDGE'],
        is_active: true,
      },
    ])
  })

  it('applies server-side status and location-type filters', async () => {
    renderRoute(<BottlesPage />, '/bottles')

    await screen.findByText('A5300')
    expect(screen.getByLabelText('Bottle ID')).toBeInTheDocument()
    expect(screen.queryByLabelText('Department')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Expiry from')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Expiry to')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Unit')).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Bottle ID'), {
      target: { value: 'B78758' },
    })
    fireEvent.change(screen.getByLabelText('Status'), {
      target: { value: 'AVAILABLE' },
    })
    fireEvent.change(screen.getByLabelText('Location type'), {
      target: { value: 'FRIDGE' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))

    await screen.findByText('No bottles matched these filters')
    expect(mockedBottles).toHaveBeenLastCalledWith(
      50,
      0,
      expect.objectContaining({
        bottle_id: 'B78758',
        status: 'AVAILABLE',
        location_type: 'FRIDGE',
      }),
    )
  })

  it('shows a checked-out user name before the barcode', async () => {
    mockedBottles.mockResolvedValue({
      items: [checkedOutBottle],
      total: 1,
      limit: 50,
      offset: 0,
    })

    renderRoute(<BottlesPage />, '/bottles')

    const userName = await screen.findByText('Bengtsson, Christoffer', {
      selector: 'strong.destination-name',
    })
    const barcode = screen.getByText('r2147', {
      selector: 'span.row-note',
    })

    expect(userName.closest('td')).toContainElement(barcode)
    expect(
      userName.compareDocumentPosition(barcode) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).not.toBe(0)
  })

  it('shows a structure thumbnail and only one bottle-detail link', async () => {
    mockedBottles.mockResolvedValue({
      items: [checkedOutBottle],
      total: 1,
      limit: 50,
      offset: 0,
    })

    renderRoute(<BottlesPage />, '/bottles')

    expect(
      await screen.findByRole('img', {
        name: 'Structure for CIMS 321',
      }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('columnheader', { name: 'Structure' }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('columnheader', { name: 'Expiry' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('link', { name: 'Open bottle B2147' }),
    ).not.toBeInTheDocument()
    expect(
      screen.getAllByRole('link', { name: checkedOutBottle.bottle_id }),
    ).toHaveLength(1)
  })

  it('restores applied filters after returning from a bottle', async () => {
    mockedBottles.mockImplementation(async (_limit, _offset, filters) => {
      const matches = filters?.bottle_id === checkedOutBottle.bottle_id
      return {
        items: matches ? [checkedOutBottle] : [],
        total: matches ? 1 : 0,
        limit: 50,
        offset: 0,
      }
    })

    render(
      <MemoryRouter initialEntries={['/bottles']}>
        <Routes>
          <Route path="/bottles" element={<BottlesPage />} />
          <Route
            path="/bottles/:bottleId"
            element={<BottleDestination />}
          />
        </Routes>
      </MemoryRouter>,
    )

    fireEvent.change(screen.getByLabelText('Bottle ID'), {
      target: { value: checkedOutBottle.bottle_id },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
    fireEvent.click(
      await screen.findByRole('link', {
        name: checkedOutBottle.bottle_id,
      }),
    )

    expect(await screen.findByText('Bottle destination')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Browser back' }))

    expect(await screen.findByDisplayValue('B2147')).toBeInTheDocument()
    await waitFor(() =>
      expect(mockedBottles).toHaveBeenLastCalledWith(
        50,
        0,
        expect.objectContaining({ bottle_id: 'B2147' }),
      ),
    )
  })
})

function BottleDestination() {
  const navigate = useNavigate()
  return (
    <div>
      <span>Bottle destination</span>
      <button type="button" onClick={() => navigate(-1)}>
        Browser back
      </button>
    </div>
  )
}
