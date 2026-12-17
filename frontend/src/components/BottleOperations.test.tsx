import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { Bottle, BottleEvent } from '../api/types'
import { AuthContext } from '../auth/context'
import { renderRoute } from '../test/render'
import { BottleOperations } from './BottleOperations'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      allSubLocations: vi.fn(),
      allUsers: vi.fn(),
      locationTypes: vi.fn(),
      checkoutBottle: vi.fn(),
      cloneBottle: vi.fn(),
      discardBottle: vi.fn(),
      adjustBottleQuantity: vi.fn(),
    },
  }
})

const bottle: Bottle = {
  bottle_id: 'B-1',
  created_by_user_code: 'admin',
  cims_id: 20,
  compound_name: 'Compound',
  structure_status: 'VALID',
  inventory_registration_id: 8,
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
  source_inventory_id: 100,
  department_id: 3,
  department_name: 'CBCS',
  registration_local_name: 'Local name',
  registration_comment: null,
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-01T00:00:00',
}

const event: BottleEvent = {
  id: 1,
  bottle_id: 'B-1',
  event_type: 'QUANTITY_ADJUSTED',
  actor_user_code: 'admin',
  actor_user_display_name: 'Administrator',
  from_sub_location_id: null,
  to_sub_location_id: null,
  previous_status: null,
  new_status: null,
  previous_location_type: null,
  new_location_type: null,
  quantity_delta: '-2',
  note: 'Used in assay.',
  occurred_at: '2026-01-01T00:00:00',
}

const authValue = {
  principal: { user_code: 'admin', role: 'ADMIN' as const },
  isCheckingSession: false,
  signIn: vi.fn(),
  signOut: vi.fn(),
}

describe('BottleOperations', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.allSubLocations).mockResolvedValue([
      {
        id: 10,
        location_id: 2,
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
        id: 22,
        location_id: 6,
        name: 'Administrator',
        kind: 'USER',
        source_storage_id: null,
        source_room_id: null,
        barcode: 'admin',
        user_code: 'admin',
        scanner_label: 'admin',
        accepted_location_types: [],
        is_active: true,
      },
    ])
    vi.mocked(api.allUsers).mockResolvedValue([
      {
        user_code: 'admin',
        display_name: 'Administrator',
        email: null,
        is_active: true,
        created_at: '2026-01-01T00:00:00',
        updated_at: '2026-01-01T00:00:00',
      },
      {
        user_code: 'reader',
        display_name: 'Reader',
        email: null,
        is_active: true,
        created_at: '2026-01-01T00:00:00',
        updated_at: '2026-01-01T00:00:00',
      },
    ])
    vi.mocked(api.locationTypes).mockResolvedValue([
      {
        code: 'FRIDGE',
        display_name: 'Fridge',
        source_label_sv: 'Kyl',
        is_active: true,
      },
    ])
    vi.mocked(api.checkoutBottle).mockResolvedValue({
      bottle_id: 'B-1',
      from_sub_location_id: 10,
      to_sub_location_id: 22,
      previous_location_type: 'FRIDGE',
      new_location_type: 'FRIDGE',
      location_type_was_assigned: false,
    })
    vi.mocked(api.adjustBottleQuantity).mockResolvedValue({
      bottle: { ...bottle, quantity_value: '8' },
      event,
    })
    vi.mocked(api.discardBottle).mockResolvedValue({
      bottle: {
        ...bottle,
        status: 'DISCARDED',
        discarded_at: '2026-01-02',
        discard_reason: 'Bottle damaged.',
      },
      event: {
        ...event,
        event_type: 'DISCARDED',
        actor_user_code: 'reader',
        actor_user_display_name: 'Reader',
        previous_status: 'AVAILABLE',
        new_status: 'DISCARDED',
        quantity_delta: null,
        note: 'Bottle damaged.',
      },
    })
  })

  it('checks a bottle out and records a quantity adjustment', async () => {
    const onChanged = vi.fn()
    renderRoute(
      <AuthContext.Provider value={authValue}>
        <BottleOperations bottle={bottle} onChanged={onChanged} />
      </AuthContext.Provider>,
    )

    await screen.findByRole('heading', { name: 'Inventory operations' })
    fireEvent.change(screen.getByLabelText('Location'), {
      target: { value: '22' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save placement' }))

    await waitFor(() =>
      expect(api.checkoutBottle).toHaveBeenCalledWith('B-1', 22),
    )

    const quantityForm = screen
      .getByRole('heading', { name: 'Adjust quantity' })
      .closest('form')
    if (!quantityForm) throw new Error('Quantity form was not rendered.')
    const quantity = within(quantityForm)
    fireEvent.change(quantity.getByLabelText('Quantity'), {
      target: { value: '8' },
    })
    fireEvent.change(quantity.getByLabelText('Mandatory reason'), {
      target: { value: 'Used in assay.' },
    })
    fireEvent.click(
      quantity.getByRole('button', { name: 'Adjust quantity' }),
    )

    await waitFor(() =>
      expect(api.adjustBottleQuantity).toHaveBeenCalledWith(
        'B-1',
        '8',
        'g',
        'Used in assay.',
      ),
    )
    expect(onChanged).toHaveBeenCalled()
  })

  it('requires a selected system user when discarding a bottle', async () => {
    const onChanged = vi.fn()
    renderRoute(
      <AuthContext.Provider value={authValue}>
        <BottleOperations bottle={bottle} onChanged={onChanged} />
      </AuthContext.Provider>,
    )

    await screen.findByRole('heading', { name: 'Inventory operations' })
    const discardForm = screen
      .getByRole('heading', { name: 'Discard bottle' })
      .closest('form')
    if (!discardForm) throw new Error('Discard form was not rendered.')
    const form = within(discardForm)
    const discardedBy = form.getByLabelText('Discarded by')

    expect(discardedBy).toBeRequired()
    expect(
      form.getByRole('option', { name: 'Reader (reader)' }),
    ).toBeInTheDocument()
    fireEvent.change(form.getByLabelText('Mandatory reason'), {
      target: { value: 'Bottle damaged.' },
    })
    fireEvent.submit(discardForm)

    await screen.findByText('Select the user who discarded the bottle.')
    expect(api.discardBottle).not.toHaveBeenCalled()

    fireEvent.change(discardedBy, { target: { value: 'reader' } })
    expect(form.queryByLabelText('Discarded date')).not.toBeInTheDocument()
    fireEvent.click(form.getByRole('button', { name: 'Discard bottle' }))

    await waitFor(() =>
      expect(api.discardBottle).toHaveBeenCalledWith(
        'B-1',
        'Bottle damaged.',
        'reader',
      ),
    )
    expect(onChanged).toHaveBeenCalledWith(
      expect.objectContaining({
        event: expect.objectContaining({
          event_type: 'DISCARDED',
          actor_user_code: 'reader',
          actor_user_display_name: 'Reader',
        }),
      }),
    )
  })

  it('opens a prefilled create page for a matching bottle', async () => {
    renderRoute(
      <AuthContext.Provider value={authValue}>
        <BottleOperations bottle={bottle} onChanged={vi.fn()} />
      </AuthContext.Provider>,
    )

    await screen.findByRole('heading', { name: 'Inventory operations' })
    const createPanel = screen
      .getByRole('heading', { name: 'Create new bottle' })
      .closest('.operation-panel')
    if (!createPanel) throw new Error('Create bottle panel was not rendered.')
    expect(
      within(createPanel as HTMLElement).getByRole('link', {
        name: 'Create new bottle',
      }),
    ).toHaveAttribute(
      'href',
      '/bottles/B-1/create',
    )
    expect(api.cloneBottle).not.toHaveBeenCalled()
  })

  it('explains the checkout-first workflow when the location only accepts the current type', async () => {
    renderRoute(
      <AuthContext.Provider value={authValue}>
        <BottleOperations bottle={bottle} onChanged={vi.fn()} />
      </AuthContext.Provider>,
    )

    const heading = await screen.findByRole('heading', {
      name: 'Change location type',
    })
    const panel = heading.closest('.operation-panel')
    if (!panel) throw new Error('Classification panel was not rendered.')
    const form = within(panel as HTMLElement)

    expect(form.queryByLabelText('New type')).not.toBeInTheDocument()
    expect(
      form.getByText(
        /This location only accepts Fridge\. Check the bottle out to a person to reclassify it/,
      ),
    ).toBeInTheDocument()
    expect(form.getByRole('button', { name: 'Change type' })).toBeDisabled()
  })

  it('offers every other type while the bottle is checked out to a person', async () => {
    vi.mocked(api.locationTypes).mockResolvedValue([
      {
        code: 'FRIDGE',
        display_name: 'Fridge',
        source_label_sv: 'Kyl',
        is_active: true,
      },
      {
        code: 'ACIDS',
        display_name: 'Acids',
        source_label_sv: 'Syror',
        is_active: true,
      },
    ])
    const checkedOut: Bottle = {
      ...bottle,
      sub_location_id: 22,
      sub_location_name: 'Administrator',
      sub_location_kind: 'USER',
      user_code: 'admin',
    }
    renderRoute(
      <AuthContext.Provider value={authValue}>
        <BottleOperations bottle={checkedOut} onChanged={vi.fn()} />
      </AuthContext.Provider>,
    )

    const heading = await screen.findByRole('heading', {
      name: 'Change location type',
    })
    const panel = heading.closest('.operation-panel')
    if (!panel) throw new Error('Classification panel was not rendered.')
    const form = within(panel as HTMLElement)
    const select = form.getByLabelText('New type')

    expect(select).toBeEnabled()
    expect(form.getByRole('option', { name: 'Acids' })).toBeInTheDocument()
    expect(
      form.queryByRole('option', { name: 'Fridge' }),
    ).not.toBeInTheDocument()
  })
})
