import { fireEvent, screen, waitFor } from '@testing-library/react'
import { AuthContext } from '../auth/context'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { renderRoute } from '../test/render'
import { OperationsPage } from './OperationsPage'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      bottleFilterOptions: vi.fn(),
      locationTypes: vi.fn(),
      allSubLocations: vi.fn(),
      allStagedBottles: vi.fn(),
      registerCompound: vi.fn(),
    },
  }
})

const authValue = {
  principal: { user_code: 'admin', role: 'ADMIN' as const },
  isCheckingSession: false,
  signIn: vi.fn(),
  signOut: vi.fn(),
}

describe('OperationsPage', () => {
  beforeEach(() => {
    vi.mocked(api.bottleFilterOptions).mockResolvedValue({
      departments: [
        {
          id: 7,
          source_org_id: 727,
          name: 'CBCS',
          business_area: null,
        },
      ],
      suppliers: [
        {
          id: 3,
          source_supplier_id: 12,
          name: 'Supplier',
        },
      ],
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
    vi.mocked(api.allSubLocations).mockResolvedValue([
      {
        id: 11,
        location_id: 4,
        name: 'A5300',
        kind: 'ROOM',
        source_storage_id: null,
        source_room_id: 1,
        barcode: null,
        user_code: null,
        scanner_label: null,
        accepted_location_types: ['FRIDGE'],
        is_active: true,
      },
      {
        id: 12,
        location_id: 4,
        name: 'Chemistry fridge',
        kind: 'STORAGE',
        source_storage_id: 20,
        source_room_id: null,
        barcode: 'SL20',
        user_code: null,
        scanner_label: 'SL20',
        accepted_location_types: ['FRIDGE'],
        is_active: true,
      },
    ])
    vi.mocked(api.allStagedBottles).mockResolvedValue([])
    vi.mocked(api.registerCompound).mockResolvedValue({
      cims_id: 501,
      inventory_registration_id: 42,
      bottle_ids: ['NEW-001'],
    })
  })

  it('registers a compound with one or more bottles', async () => {
    renderRoute(
      <AuthContext.Provider value={authValue}>
        <OperationsPage />
      </AuthContext.Provider>,
      '/operations',
    )

    await screen.findByRole('heading', {
      name: 'Register compound and bottles',
    })
    fireEvent.change(screen.getByLabelText('Compound name'), {
      target: { value: 'New compound' },
    })
    fireEvent.change(screen.getByLabelText('Department'), {
      target: { value: '7' },
    })
    fireEvent.change(screen.getByLabelText('Home destination'), {
      target: { value: '11' },
    })
    fireEvent.change(screen.getByLabelText('Barcode'), {
      target: { value: 'NEW-001' },
    })
    fireEvent.change(screen.getByLabelText('Destination'), {
      target: { value: '12' },
    })
    fireEvent.change(screen.getByLabelText('Location type'), {
      target: { value: 'FRIDGE' },
    })
    fireEvent.change(screen.getByLabelText('Quantity'), {
      target: { value: '250' },
    })
    fireEvent.change(screen.getByLabelText('Unit'), {
      target: { value: 'ml' },
    })
    fireEvent.click(
      screen.getByRole('button', { name: 'Register inventory' }),
    )

    await waitFor(() =>
      expect(api.registerCompound).toHaveBeenCalledWith(
        expect.objectContaining({
          name: 'New compound',
          registration: expect.objectContaining({
            department_id: 7,
            home_sub_location_id: 11,
          }),
          bottles: [
            expect.objectContaining({
              bottle_id: 'NEW-001',
              sub_location_id: 12,
              location_type: 'FRIDGE',
              quantity_value: '250',
              quantity_unit: 'ml',
            }),
          ],
        }),
      ),
    )
    expect(
      await screen.findByText(/Registered NEW-001/),
    ).toBeInTheDocument()
  })
})
