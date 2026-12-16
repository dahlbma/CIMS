import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../api/client'
import type { Bottle, SubLocation } from '../api/types'
import { AuthContext } from '../auth/context'
import { renderRoute } from '../test/render'
import {
  playScannerSound,
  prepareScannerSounds,
} from '../utils/scannerAudio'
import { CheckInOutPage } from './CheckInOutPage'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      bottle: vi.fn(),
      subLocationByScannerLabel: vi.fn(),
      checkoutBottle: vi.fn(),
      checkinBottle: vi.fn(),
    },
  }
})

vi.mock('../utils/scannerAudio', () => ({
  prepareScannerSounds: vi.fn(),
  playScannerSound: vi.fn(),
}))

const authValue = {
  principal: { user_code: 'admin', role: 'ADMIN' as const },
  isCheckingSession: false,
  signIn: vi.fn(),
  signOut: vi.fn(),
}

function makeBottle(overrides: Partial<Bottle> = {}): Bottle {
  return {
    bottle_id: 'B-1',
    created_by_user_code: null,
    cims_id: 500,
    compound_name: 'Ethanol',
    structure_status: 'VALID',
    inventory_registration_id: 42,
    sub_location_id: 21,
    sub_location_name: 'Admin',
    sub_location_kind: 'USER',
    sub_location_barcode: 'r-admin',
    sub_location_scanner_label: 'r-admin',
    location_type: 'FRIDGE',
    quantity_value: '250',
    quantity_unit: 'ml',
    normalized_quantity_value: '250',
    normalized_quantity_unit: 'ml',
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
    status: 'CHECKED_OUT',
    is_placeholder_id: false,
    discarded_at: null,
    discard_reason: null,
    location_id: 8,
    location_name: 'Users CIMS',
    user_code: 'admin',
    source_year: 2026,
    source_inventory_id: 1001,
    department_id: 7,
    department_name: 'CBCS',
    registration_local_name: null,
    registration_comment: null,
    created_at: '2026-12-16T07:00:00Z',
    updated_at: '2026-12-16T07:00:00Z',
    ...overrides,
  }
}

function makeDestination(
  overrides: Partial<SubLocation> = {},
): SubLocation {
  return {
    id: 12,
    location_id: 4,
    name: 'Chemistry fridge',
    kind: 'STORAGE',
    source_storage_id: 10,
    source_room_id: null,
    barcode: 'SL10',
    user_code: null,
    scanner_label: 'SL10',
    accepted_location_types: ['FRIDGE'],
    is_active: true,
    ...overrides,
  }
}

const moveResult = {
  bottle_id: 'B-1',
  from_sub_location_id: 21,
  to_sub_location_id: 12,
  previous_location_type: 'FRIDGE',
  new_location_type: 'FRIDGE',
  location_type_was_assigned: false,
}

function renderPage() {
  return renderRoute(
    <AuthContext.Provider value={authValue}>
      <CheckInOutPage />
    </AuthContext.Provider>,
    '/check-in-out',
  )
}

describe('CheckInOutPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(prepareScannerSounds).mockReturnValue(undefined)
    vi.mocked(playScannerSound).mockResolvedValue(undefined)
    vi.mocked(api.bottle).mockResolvedValue(makeBottle())
    vi.mocked(api.subLocationByScannerLabel).mockImplementation(
      async (label) => {
        if (label === 'SL10') return makeDestination()
        throw new ApiError(404, `Sub-location ${label} was not found.`)
      },
    )
    vi.mocked(api.checkinBottle).mockResolvedValue(moveResult)
    vi.mocked(api.checkoutBottle).mockResolvedValue({
      ...moveResult,
      from_sub_location_id: 12,
      to_sub_location_id: 21,
    })
  })

  it('keeps a box selected for multiple bottle scans', async () => {
    const user = userEvent.setup()
    vi.mocked(api.bottle)
      .mockResolvedValueOnce(makeBottle())
      .mockResolvedValueOnce(
        makeBottle({
          bottle_id: 'B-2',
          compound_name: 'Acetone',
        }),
      )
    vi.mocked(api.checkinBottle).mockResolvedValueOnce(moveResult)
      .mockResolvedValueOnce({
        ...moveResult,
        bottle_id: 'B-2',
      })
    renderPage()

    expect(
      screen.getByRole('heading', { name: 'Scan location' }),
    ).toBeInTheDocument()
    const locationInput = screen.getByLabelText('Location barcode')
    await waitFor(() => expect(locationInput).toHaveFocus())

    await user.type(locationInput, '+BSL10${enter}')
    expect(
      screen.getByRole('heading', {
        name: 'Scan bottle or location',
      }),
    ).toBeInTheDocument()
    const bottleInput = await screen.findByLabelText(
      'Bottle or location barcode',
    )
    expect(bottleInput).toHaveFocus()

    await user.type(bottleInput, '+BB-1${enter}')

    expect(
      await screen.findByText('Checked in B-1'),
    ).toBeInTheDocument()
    expect(api.bottle).toHaveBeenCalledWith('B-1')
    expect(api.subLocationByScannerLabel).toHaveBeenCalledWith('SL10')
    expect(api.checkinBottle).toHaveBeenCalledWith('B-1', 12)
    expect(playScannerSound).toHaveBeenCalledWith('success')

    const nextBottleInput = screen.getByLabelText(
      'Bottle or location barcode',
    )
    expect(nextBottleInput).toHaveValue('')
    expect(nextBottleInput).toHaveFocus()

    await user.type(nextBottleInput, 'B-2{enter}')
    expect(
      await screen.findByText('Checked in B-2'),
    ).toBeInTheDocument()
    expect(api.subLocationByScannerLabel).toHaveBeenCalledTimes(3)
    expect(api.bottle).toHaveBeenNthCalledWith(2, 'B-2')
    expect(api.checkinBottle).toHaveBeenNthCalledWith(2, 'B-2', 12)
    expect(
      screen.getByLabelText('Bottle or location barcode'),
    ).toHaveFocus()

    await user.click(
      screen.getByRole('button', { name: 'Change location' }),
    )
    expect(screen.getByLabelText('Location barcode')).toHaveFocus()
    expect(
      screen.getByRole('heading', { name: 'Scan location' }),
    ).toBeInTheDocument()
  })

  it('checks out bottles to the same chemist until the location is changed', async () => {
    const user = userEvent.setup()
    const storedBottle = (bottleId: string) =>
      makeBottle({
        bottle_id: bottleId,
        sub_location_id: 12,
        sub_location_name: 'Chemistry fridge',
        sub_location_kind: 'STORAGE',
        sub_location_barcode: 'SL10',
        sub_location_scanner_label: 'SL10',
        status: 'AVAILABLE',
        location_name: 'A5300',
        user_code: null,
      })
    vi.mocked(api.bottle)
      .mockResolvedValueOnce(storedBottle('B-1'))
      .mockResolvedValueOnce(storedBottle('B-2'))
    vi.mocked(api.subLocationByScannerLabel).mockImplementation(
      async (label) => {
        if (label !== 'r1696') {
          throw new ApiError(
            404,
            `Sub-location ${label} was not found.`,
          )
        }
        return makeDestination({
          id: 21,
          location_id: 8,
          name: 'Test Chemist',
          kind: 'USER',
          source_storage_id: null,
          barcode: 'r1696',
          user_code: 'r1696',
          scanner_label: 'r1696',
          accepted_location_types: [],
        })
      },
    )
    renderPage()

    await user.type(
      screen.getByLabelText('Location barcode'),
      'r1696{enter}',
    )
    await screen.findByLabelText('Bottle or location barcode')
    expect(api.subLocationByScannerLabel).toHaveBeenCalledWith('r1696')
    expect(api.bottle).not.toHaveBeenCalled()

    await user.type(
      screen.getByLabelText('Bottle or location barcode'),
      'B-1{enter}',
    )

    expect(
      await screen.findByText('Checked out B-1'),
    ).toBeInTheDocument()
    expect(api.checkoutBottle).toHaveBeenCalledWith('B-1', 21)
    expect(api.subLocationByScannerLabel).toHaveBeenCalledWith('r1696')
    expect(api.bottle).toHaveBeenCalledWith('B-1')
    expect(api.checkinBottle).not.toHaveBeenCalled()
    expect(playScannerSound).toHaveBeenCalledWith('success')

    const nextBottleInput = screen.getByLabelText(
      'Bottle or location barcode',
    )
    expect(nextBottleInput).toHaveValue('')
    expect(nextBottleInput).toHaveFocus()
    expect(nextBottleInput).not.toBeDisabled()
    expect(screen.getByText('r1696')).toBeInTheDocument()

    await user.type(nextBottleInput, 'B-2{enter}')
    expect(
      await screen.findByText('Checked out B-2'),
    ).toBeInTheDocument()
    expect(api.subLocationByScannerLabel).toHaveBeenCalledTimes(3)
    expect(api.checkoutBottle).toHaveBeenNthCalledWith(2, 'B-2', 21)
    expect(
      screen.getByLabelText('Bottle or location barcode'),
    ).toHaveFocus()
  })

  it('rejects an incompatible bottle and keeps the selected box active', async () => {
    const user = userEvent.setup()
    vi.mocked(api.subLocationByScannerLabel).mockImplementation(
      async (label) => {
        if (label !== 'SL20') {
          throw new ApiError(
            404,
            `Sub-location ${label} was not found.`,
          )
        }
        return makeDestination({
          name: 'Organic cabinet',
          barcode: 'SL20',
          scanner_label: 'SL20',
          accepted_location_types: ['ORGANIC_COMPOUNDS'],
        })
      },
    )
    renderPage()

    await user.type(
      screen.getByLabelText('Location barcode'),
      'SL20{enter}',
    )
    await user.type(
      await screen.findByLabelText('Bottle or location barcode'),
      'B-1{enter}',
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /Wrong location/,
    )
    expect(api.checkinBottle).not.toHaveBeenCalled()
    expect(api.checkoutBottle).not.toHaveBeenCalled()
    expect(playScannerSound).toHaveBeenCalledWith('failure')
    expect(
      screen.getByLabelText('Bottle or location barcode'),
    ).toHaveFocus()
    expect(screen.getByText('SL20')).toBeInTheDocument()
  })

  it('switches locations anywhere in a bottle scan sequence', async () => {
    const user = userEvent.setup()
    const boxOne = makeDestination()
    const chemist = makeDestination({
      id: 21,
      location_id: 8,
      name: 'Koolmeister, Tobias',
      kind: 'USER',
      source_storage_id: null,
      barcode: 'r1696',
      user_code: 'r1696',
      scanner_label: 'r1696',
      accepted_location_types: [],
    })
    const boxTwo = makeDestination({
      id: 22,
      name: 'Second fridge',
      barcode: 'SL20',
      scanner_label: 'SL20',
    })
    const destinations = new Map([
      ['SL10', boxOne],
      ['r1696', chemist],
      ['SL20', boxTwo],
    ])
    vi.mocked(api.subLocationByScannerLabel).mockImplementation(
      async (label) => {
        const found = destinations.get(label)
        if (found) return found
        throw new ApiError(404, `Sub-location ${label} was not found.`)
      },
    )
    vi.mocked(api.bottle).mockImplementation(async (bottleId) =>
      makeBottle({
        bottle_id: bottleId,
        sub_location_kind: 'STORAGE',
        sub_location_name: 'Source fridge',
        sub_location_barcode: 'SOURCE',
        sub_location_scanner_label: 'SOURCE',
        status: 'AVAILABLE',
      }),
    )
    renderPage()

    const scan = async (value: string) => {
      const input = screen.getByLabelText(
        screen.queryByLabelText('Location barcode')
          ? 'Location barcode'
          : 'Bottle or location barcode',
      )
      await user.type(input, `${value}{enter}`)
    }

    await scan('SL10')
    await scan('B1')
    await scan('B2')
    await scan('B3')
    await scan('r1696')
    await scan('B4')
    await scan('SL20')
    await scan('B5')
    await scan('B6')

    expect(api.bottle).toHaveBeenCalledTimes(6)
    expect(api.checkinBottle).toHaveBeenNthCalledWith(1, 'B1', 12)
    expect(api.checkinBottle).toHaveBeenNthCalledWith(2, 'B2', 12)
    expect(api.checkinBottle).toHaveBeenNthCalledWith(3, 'B3', 12)
    expect(api.checkoutBottle).toHaveBeenCalledTimes(1)
    expect(api.checkoutBottle).toHaveBeenCalledWith('B4', 21)
    expect(api.checkinBottle).toHaveBeenNthCalledWith(4, 'B5', 22)
    expect(api.checkinBottle).toHaveBeenNthCalledWith(5, 'B6', 22)
    expect(api.subLocationByScannerLabel).toHaveBeenCalledTimes(9)
    expect(
      screen.getByLabelText('Bottle or location barcode'),
    ).toHaveFocus()
  })
})
