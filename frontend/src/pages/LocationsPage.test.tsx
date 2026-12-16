import { fireEvent, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { Bottle } from '../api/types'
import { renderRoute } from '../test/render'
import { LocationsPage } from './LocationsPage'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      allLocations: vi.fn(),
      allSubLocations: vi.fn(),
      bottles: vi.fn(),
      printSubLocationLabel: vi.fn(),
    },
  }
})

const bottle: Bottle = {
  bottle_id: 'B-100',
  created_by_user_code: 'admin',
  cims_id: 23,
  compound_name: 'Ethanol',
  structure_status: 'VALID',
  inventory_registration_id: 7,
  sub_location_id: 20,
  sub_location_name: 'Chemistry fridge',
  sub_location_kind: 'STORAGE',
  sub_location_barcode: 'r6025',
  sub_location_scanner_label: 'r6025',
  location_type: 'FRIDGE',
  quantity_value: '500',
  quantity_unit: 'ml',
  normalized_quantity_value: '0.5',
  normalized_quantity_unit: 'l',
  item_count: 1,
  supplier_id: 2,
  supplier_name: 'Supplier',
  purchaser_reference: null,
  article_number: null,
  concentration: null,
  package_size: null,
  package_unit: null,
  quality: null,
  batch_number: null,
  expiry_raw: '0',
  expiry_date: null,
  free_text: null,
  import_country: null,
  status: 'AVAILABLE',
  is_placeholder_id: false,
  discarded_at: null,
  discard_reason: null,
  location_id: 10,
  location_name: 'A5300',
  user_code: null,
  source_year: 2026,
  source_inventory_id: 100,
  department_id: 1,
  department_name: 'CBCS',
  registration_local_name: 'Ethanol',
  registration_comment: null,
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-01T00:00:00',
}

describe('LocationsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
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
        building: 'Alfa 5',
        floor: 'A5',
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
    vi.mocked(api.bottles).mockResolvedValue({
      items: [bottle],
      total: 1,
      limit: 25,
      offset: 0,
    })
    vi.mocked(api.printSubLocationLabel).mockResolvedValue({
      label_type: 'SUBLOCATION',
      barcode: 'r6025',
      short_text: 'Chemistry fridge',
      printer: 'HD-ZD421t',
    })
  })

  it('prints a visible sub-location without expanding its bottles', async () => {
    renderRoute(<LocationsPage />, '/locations')

    fireEvent.click(
      await screen.findByRole('button', { name: /A5300/ }),
    )
    const printButton = await screen.findByRole('button', {
      name: 'Print sublocation label for Chemistry fridge',
    })

    fireEvent.click(printButton)

    expect(api.printSubLocationLabel).toHaveBeenCalledWith(20)
    expect(api.bottles).not.toHaveBeenCalled()
    expect(
      await screen.findByText(
        'Sublocation label r6025 was submitted to HD-ZD421t.',
      ),
    ).toBeInTheDocument()
  })

  it('disables printing for a sub-location without a barcode', async () => {
    vi.mocked(api.allSubLocations).mockResolvedValue([
      {
        id: 21,
        location_id: 10,
        name: 'Unbarcoded room',
        kind: 'ROOM',
        source_storage_id: null,
        source_room_id: 3382,
        barcode: null,
        user_code: null,
        scanner_label: null,
        accepted_location_types: [],
        is_active: true,
      },
    ])
    renderRoute(<LocationsPage />, '/locations')

    fireEvent.click(
      await screen.findByRole('button', { name: /A5300/ }),
    )

    expect(
      await screen.findByRole('button', {
        name: 'Print sublocation label for Unbarcoded room',
      }),
    ).toBeDisabled()
    expect(api.printSubLocationLabel).not.toHaveBeenCalled()
  })

  it('expands a location, sub-location and lazy bottle contents', async () => {
    renderRoute(<LocationsPage />, '/locations')

    const location = await screen.findByRole('button', {
      name: /A5300/,
    })
    expect(screen.queryByText('Chemistry fridge')).not.toBeInTheDocument()
    expect(api.bottles).not.toHaveBeenCalled()

    fireEvent.click(location)
    const subLocation = await screen.findByRole('button', {
      name: /^Chemistry fridge/,
    })
    fireEvent.click(subLocation)

    expect(
      await screen.findByRole('link', { name: 'B-100' }),
    ).toBeInTheDocument()
    expect(api.bottles).toHaveBeenCalledWith(
      25,
      0,
      { sub_location_id: 20 },
    )

    fireEvent.click(subLocation)
    await waitFor(() =>
      expect(
        screen.queryByRole('link', { name: 'B-100' }),
      ).not.toBeInTheDocument(),
    )
  })

  it('reveals matching hierarchy branches during search', async () => {
    renderRoute(<LocationsPage />, '/locations')

    await screen.findByRole('button', { name: /A5300/ })
    fireEvent.change(
      screen.getByLabelText('Search locations and sub-locations'),
      { target: { value: 'r6025' } },
    )

    expect(
      await screen.findByRole('button', { name: /^Chemistry fridge/ }),
    ).toBeInTheDocument()
    expect(api.bottles).not.toHaveBeenCalled()

    fireEvent.click(
      screen.getByRole('button', { name: /^Chemistry fridge/ }),
    )
    expect(
      await screen.findByRole('link', { name: 'B-100' }),
    ).toBeInTheDocument()
    expect(api.bottles).toHaveBeenCalledWith(
      25,
      0,
      { sub_location_id: 20 },
    )
  })
})
