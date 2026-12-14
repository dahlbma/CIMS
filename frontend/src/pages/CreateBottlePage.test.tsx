import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { Bottle } from '../api/types'
import { AuthContext } from '../auth/context'
import { CreateBottlePage } from './CreateBottlePage'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      bottle: vi.fn(),
      allUsers: vi.fn(),
      previewBottleClone: vi.fn(),
      cloneBottle: vi.fn(),
    },
  }
})

const sourceBottle: Bottle = {
  bottle_id: 'B-100',
  created_by_user_code: 'admin',
  cims_id: 321,
  compound_name: 'Source compound',
  inventory_registration_id: 8,
  sub_location_id: 12,
  sub_location_name: 'Chemistry fridge',
  sub_location_kind: 'STORAGE',
  sub_location_barcode: 'SL-12',
  sub_location_scanner_label: 'SL-12',
  location_type: 'FRIDGE',
  quantity_value: '250',
  quantity_unit: 'ml',
  normalized_quantity_value: '0.25',
  normalized_quantity_unit: 'l',
  item_count: 2,
  supplier_id: 5,
  supplier_name: 'Supplier AB',
  purchaser_reference: 'PO-123',
  article_number: 'ART-456',
  concentration: '1 M',
  package_size: '250',
  package_unit: 'ml',
  quality: 'Analytical',
  batch_number: 'LOT-7',
  expiry_raw: '2026-12-31',
  expiry_date: '2026-12-31',
  free_text: 'Keep tightly closed.',
  import_country: 'Sweden',
  status: 'AVAILABLE',
  is_placeholder_id: false,
  discarded_at: null,
  discard_reason: null,
  location_id: 2,
  location_name: 'A5300',
  user_code: null,
  source_year: 2026,
  source_inventory_id: 1001,
  department_id: 3,
  department_name: 'CBCS',
  registration_local_name: 'Annual registration',
  registration_comment: null,
  created_at: '2026-12-01T00:00:00',
  updated_at: '2026-12-01T00:00:00',
}

describe('CreateBottlePage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.bottle).mockResolvedValue(sourceBottle)
    vi.mocked(api.previewBottleClone).mockResolvedValue({
      new_bottle_id: 'B78754',
    })
    vi.mocked(api.allUsers).mockResolvedValue([
      {
        user_code: 'r-reader',
        display_name: 'Reader',
        email: null,
        is_active: true,
        created_at: '2026-01-01T00:00:00',
        updated_at: '2026-01-01T00:00:00',
      },
    ])
    vi.mocked(api.cloneBottle).mockResolvedValue({
      bottle: {
        ...sourceBottle,
        bottle_id: 'B78754',
      },
      event: {
        id: 10,
        bottle_id: 'B78754',
        event_type: 'REGISTERED',
        actor_user_code: 'r-reader',
        actor_user_display_name: 'Reader',
        from_sub_location_id: null,
        to_sub_location_id: 12,
        previous_status: null,
        new_status: 'AVAILABLE',
        previous_location_type: null,
        new_location_type: 'FRIDGE',
        quantity_delta: null,
        note: 'Bottle created from bottle B-100.',
        occurred_at: '2026-12-14T08:20:00',
      },
    })
  })

  it('opens with copied fields and creates after registrar selection', async () => {
    render(
      <AuthContext.Provider
        value={{
          principal: { user_code: 'admin', role: 'ADMIN' },
          isCheckingSession: false,
          signIn: vi.fn(),
          signOut: vi.fn(),
        }}
      >
        <MemoryRouter initialEntries={['/bottles/B-100/create']}>
          <Routes>
            <Route
              path="/bottles/:bottleId/create"
              element={<CreateBottlePage />}
            />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    expect(
      await screen.findByRole('heading', { name: 'Create new bottle' }),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('New bottle ID')).toHaveValue(
      'B78754',
    )
    expect(screen.getByLabelText('Source bottle ID')).toHaveValue('B-100')
    expect(screen.getByLabelText('Destination')).toHaveValue(
      'Chemistry fridge',
    )
    expect(screen.getByLabelText('Quantity')).toHaveValue('250')
    expect(screen.getByLabelText('Unit')).toHaveValue('ml')
    expect(screen.getByLabelText('Supplier')).toHaveValue('Supplier AB')
    expect(screen.getByLabelText('Batch number')).toHaveValue('LOT-7')
    expect(screen.getByLabelText('Notes')).toHaveValue(
      'Keep tightly closed.',
    )
    expect(screen.getByLabelText('Source bottle ID')).toHaveAttribute(
      'readonly',
    )

    fireEvent.submit(
      screen.getByRole('button', { name: 'Create new bottle' }).closest(
        'form',
      ) as HTMLFormElement,
    )
    expect(
      await screen.findByText('Select who is registering the new bottle.'),
    ).toBeInTheDocument()
    expect(api.cloneBottle).not.toHaveBeenCalled()

    fireEvent.change(screen.getByLabelText('Registered by'), {
      target: { value: 'r-reader' },
    })
    fireEvent.click(
      screen.getByRole('button', { name: 'Create new bottle' }),
    )

    await waitFor(() =>
      expect(api.cloneBottle).toHaveBeenCalledWith(
        'B-100',
        'B78754',
        'r-reader',
      ),
    )
    expect(
      await screen.findByRole('link', { name: 'Open B78754' }),
    ).toHaveAttribute('href', '/bottles/B78754')
  })
})
