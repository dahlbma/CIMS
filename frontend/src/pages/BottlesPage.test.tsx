import { fireEvent, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { BottlesPage } from './BottlesPage'
import { renderRoute } from '../test/render'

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
    },
  }
})

const mockedBottles = vi.mocked(api.bottles)

describe('BottlesPage', () => {
  beforeEach(() => {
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
})
