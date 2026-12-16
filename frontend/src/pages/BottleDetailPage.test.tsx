import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { Bottle, BottleMutation } from '../api/types'
import { AuthContext } from '../auth/context'
import { BottleDetailPage } from './BottleDetailPage'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      bottle: vi.fn(),
      bottleEvents: vi.fn(),
      printBottleLabel: vi.fn(),
    },
  }
})

vi.mock('../components/BottleOperations', () => ({
  BottleOperations: ({
    bottle,
    onChanged,
  }: {
    bottle: Bottle
    onChanged: (mutation?: BottleMutation) => void
  }) => (
    <button
      type="button"
      onClick={() =>
        onChanged({
          bottle: {
            ...bottle,
            status: 'DISCARDED',
            discarded_at: '2026-12-14',
            discard_reason: 'Damaged cap.',
          },
          event: {
            id: 12,
            bottle_id: bottle.bottle_id,
            event_type: 'DISCARDED',
            actor_user_code: 'discard-user',
            actor_user_display_name: 'Discard User',
            from_sub_location_id: bottle.sub_location_id,
            to_sub_location_id: bottle.sub_location_id,
            previous_status: bottle.status,
            new_status: 'DISCARDED',
            previous_location_type: bottle.location_type,
            new_location_type: bottle.location_type,
            quantity_delta: null,
            note: 'Damaged cap.',
            occurred_at: '2026-12-14T07:30:00',
          },
        })
      }
    >
      Complete discard
    </button>
  ),
}))

const bottle: Bottle = {
  bottle_id: '94961',
  created_by_user_code: 'admin',
  cims_id: 321,
  compound_name: 'trans-Test compound',
  structure_status: 'VALID',
  inventory_registration_id: 1,
  sub_location_id: 10,
  sub_location_name: 'A5300',
  sub_location_kind: 'ROOM',
  sub_location_barcode: null,
  sub_location_scanner_label: null,
  location_type: 'FRIDGE',
  quantity_value: '10',
  quantity_unit: 'g',
  normalized_quantity_value: null,
  normalized_quantity_unit: null,
  item_count: 1,
  supplier_id: null,
  supplier_name: null,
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
  status: 'AVAILABLE',
  is_placeholder_id: false,
  discarded_at: null,
  discard_reason: null,
  location_id: 2,
  location_name: 'A5300',
  user_code: null,
  source_year: 2026,
  source_inventory_id: 1,
  department_id: 3,
  department_name: 'CBCS',
  registration_local_name: 'Test registration',
  registration_comment: null,
  created_at: '2026-12-01T00:00:00',
  updated_at: '2026-12-01T00:00:00',
}

describe('BottleDetailPage discard state', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.bottle).mockResolvedValue(bottle)
    vi.mocked(api.bottleEvents).mockResolvedValue({
      items: [],
      total: 0,
      limit: 100,
      offset: 0,
    })
    vi.mocked(api.printBottleLabel).mockResolvedValue({
      label_type: 'BOTTLE',
      barcode: bottle.bottle_id,
      short_text: 'C5H8O2',
      printer: 'HD-ZD421t',
    })
  })

  it('submits the bottle label from the page action', async () => {
    render(
      <AuthContext.Provider
        value={{
          principal: { user_code: 'reader', role: 'READER' },
          isCheckingSession: false,
          signIn: vi.fn(),
          signOut: vi.fn(),
        }}
      >
        <MemoryRouter initialEntries={['/bottles/94961']}>
          <Routes>
            <Route
              path="/bottles/:bottleId"
              element={<BottleDetailPage />}
            />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    expect(
      await screen.findByRole('heading', {
        name: 'trans-Test compound',
      }),
    ).toBeInTheDocument()
    fireEvent.click(
      screen.getByRole('button', { name: 'Print bottle' }),
    )

    expect(api.printBottleLabel).toHaveBeenCalledWith('94961')
    expect(
      await screen.findByText(
        'Bottle label 94961 was submitted to HD-ZD421t.',
      ),
    ).toBeInTheDocument()
  })

  it('shows the discarded field and audit event immediately after discard', async () => {
    render(
      <AuthContext.Provider
        value={{
          principal: { user_code: 'admin', role: 'ADMIN' },
          isCheckingSession: false,
          signIn: vi.fn(),
          signOut: vi.fn(),
        }}
      >
        <MemoryRouter initialEntries={['/bottles/94961']}>
          <Routes>
            <Route
              path="/bottles/:bottleId"
              element={<BottleDetailPage />}
            />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    const discardedTerm = await screen.findByText('Discarded', {
      selector: 'dt',
    })
    expect(
      within(discardedTerm.parentElement as HTMLElement).getByText('No'),
    ).toBeInTheDocument()
    const createdBy = screen.getByText('Created by', { selector: 'dt' })
    expect(
      within(createdBy.parentElement as HTMLElement).getByText('admin'),
    ).toBeInTheDocument()
    expect(
      screen.queryByText('Expiry', { selector: 'dt, .summary-tile > span' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByText('Item count', { selector: 'dt' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByText('Import country', { selector: 'dt' }),
    ).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Complete discard' }))

    expect(
      await screen.findByText('This bottle is discarded'),
    ).toBeInTheDocument()
    expect(
      within(discardedTerm.parentElement as HTMLElement).getByText('Yes'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('14 Dec 2026', { selector: 'dd' }),
    ).toBeInTheDocument()
    const discardEvent = screen
      .getByText('Discarded', {
        selector: '.timeline__heading strong',
      })
      .closest('li')
    if (!discardEvent) throw new Error('Discard event was not rendered.')
    expect(
      within(discardEvent).getByText(
        /By Discard User \(discard-user\)/,
      ),
    ).toBeInTheDocument()
    expect(
      within(discardEvent).getByText('Damaged cap.', { selector: 'p' }),
    ).toBeInTheDocument()
  })
})
