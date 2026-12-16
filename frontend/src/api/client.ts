import type {
  AddBottlesRequest,
  Bottle,
  BottleEvent,
  BottleFilterOptions,
  BottleFilters,
  BottleMoveResult,
  BottleMutation,
  Compound,
  CloneBottleOverrides,
  DataQuality,
  InventoryRegistration,
  LabelPrintResponse,
  Location,
  LocationType,
  LoginResponse,
  MolecularWeightOrder,
  Page,
  Principal,
  RegisterCompoundRequest,
  RegisterCompoundStructureRequest,
  RegisterInventoryResponse,
  StructureSearchRequest,
  StructureSearchResponse,
  StagedBottle,
  SubLocation,
  User,
  UserCreateRequest,
} from './types'
import { normalizeScannedBarcode } from '../utils/barcode'

const TOKEN_KEY = 'cims.api-token'
const DEFAULT_BASE_URL = 'http://127.0.0.1:8000/api'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') || DEFAULT_BASE_URL

export function getStoredToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY)
}

export function storeToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token)
}

export function clearToken(): void {
  sessionStorage.removeItem(TOKEN_KEY)
}

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getStoredToken()
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  if (options.body) {
    headers.set('Content-Type', 'application/json')
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  let response: Response
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...options,
      headers,
    })
  } catch {
    throw new ApiError(
      0,
      `Cannot reach the CIMS API at ${apiBaseUrl}. Check that the backend is running.`,
    )
  }

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}.`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload.detail) detail = payload.detail
    } catch {
      // Keep the status-based fallback.
    }
    throw new ApiError(response.status, detail)
  }
  return (await response.json()) as T
}

export async function structureImageBlob(
  cimsId: number,
  width: number,
  height: number,
): Promise<Blob> {
  const token = getStoredToken()
  const url = `${apiBaseUrl}/compounds/${cimsId}/structure.svg?width=${width}&height=${height}`
  const response = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  })
  if (!response.ok) {
    throw new ApiError(
      response.status,
      `Unable to load structure image for CIMS ${cimsId}.`,
    )
  }
  return response.blob()
}

function withPage(
  path: string,
  limit: number,
  offset: number,
  parameters: Record<string, string | number | boolean | undefined> = {},
): string {
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  for (const [name, value] of Object.entries(parameters)) {
    if (value !== undefined && value !== '') {
      query.set(name, String(value))
    }
  }
  return `${path}?${query.toString()}`
}

async function getAllPages<T>(
  load: (limit: number, offset: number) => Promise<Page<T>>,
): Promise<T[]> {
  const items: T[] = []
  const limit = 200
  let offset = 0
  let total = Number.POSITIVE_INFINITY
  while (offset < total) {
    const page = await load(limit, offset)
    items.push(...page.items)
    total = page.total
    offset += page.items.length
    if (page.items.length === 0) break
  }
  return items
}

export const api = {
  login(username: string, password: string) {
    return request<LoginResponse>('/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    })
  },

  me: () => request<Principal>('/me'),

  compounds(
    limit = 25,
    offset = 0,
    search?: string,
    molecularWeightOrder?: MolecularWeightOrder,
  ) {
    return request<Page<Compound>>(
      withPage('/compounds', limit, offset, {
        search,
        molecular_weight_order: molecularWeightOrder,
      }),
    )
  },

  compound(cimsId: number) {
    return request<Compound>(`/compounds/${cimsId}`)
  },

  structureImage: structureImageBlob,

  saveCompoundStructure(cimsId: number, sourceSmiles: string) {
    return request<Compound>(`/compounds/${cimsId}/structure`, {
      method: 'POST',
      body: JSON.stringify({ source_smiles: sourceSmiles }),
    })
  },

  registerCompoundStructure(payload: RegisterCompoundStructureRequest) {
    return request<Compound>('/compound-structures', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  searchStructures(payload: StructureSearchRequest) {
    return request<StructureSearchResponse>('/search/structure', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  compoundBottles(cimsId: number, limit = 100, offset = 0) {
    return request<Page<Bottle>>(
      withPage(`/compounds/${cimsId}/bottles`, limit, offset),
    )
  },

  compoundRegistrations(cimsId: number) {
    return request<InventoryRegistration[]>(
      `/compounds/${cimsId}/registrations`,
    )
  },

  registerCompound(payload: RegisterCompoundRequest) {
    return request<RegisterInventoryResponse>('/compounds', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  addCompoundBottles(cimsId: number, payload: AddBottlesRequest) {
    return request<RegisterInventoryResponse>(
      `/compounds/${cimsId}/bottles`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    )
  },

  bottles(
    limit = 50,
    offset = 0,
    filters: BottleFilters = {},
  ) {
    return request<Page<Bottle>>(
      withPage('/bottles', limit, offset, filters),
    )
  },

  bottle(bottleId: string) {
    return request<Bottle>(
      `/bottles/${encodeURIComponent(normalizeScannedBarcode(bottleId))}`,
    )
  },

  printBottleLabel(bottleId: string) {
    return request<LabelPrintResponse>(
      `/bottles/${encodeURIComponent(bottleId)}/label`,
      { method: 'POST' },
    )
  },

  bottleEvents(bottleId: string, limit = 100, offset = 0) {
    return request<Page<BottleEvent>>(
      withPage(
        `/bottles/${encodeURIComponent(bottleId)}/events`,
        limit,
        offset,
      ),
    )
  },

  moveBottle(
    bottleId: string,
    payload: {
      destination_id: number
      requested_location_type?: string
    },
  ) {
    return request<BottleMoveResult>(
      `/bottles/${encodeURIComponent(bottleId)}/move`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    )
  },

  checkoutBottle(bottleId: string, destinationId: number) {
    return request<BottleMoveResult>(
      `/bottles/${encodeURIComponent(bottleId)}/checkout`,
      {
        method: 'POST',
        body: JSON.stringify({ destination_id: destinationId }),
      },
    )
  },

  checkinBottle(
    bottleId: string,
    destinationId: number,
    requestedLocationType?: string,
  ) {
    return request<BottleMoveResult>(
      `/bottles/${encodeURIComponent(bottleId)}/checkin`,
      {
        method: 'POST',
        body: JSON.stringify({
          destination_id: destinationId,
          requested_location_type: requestedLocationType || undefined,
        }),
      },
    )
  },

  discardBottle(
    bottleId: string,
    reason: string,
    actorUserCode: string,
  ) {
    return request<BottleMutation>(
      `/bottles/${encodeURIComponent(bottleId)}/discard`,
      {
        method: 'POST',
        body: JSON.stringify({
          actor_user_code: actorUserCode,
          reason,
        }),
      },
    )
  },

  restoreBottle(bottleId: string, reason: string) {
    return request<BottleMutation>(
      `/bottles/${encodeURIComponent(bottleId)}/restore`,
      {
        method: 'POST',
        body: JSON.stringify({ reason }),
      },
    )
  },

  previewBottleClone(bottleId: string) {
    return request<{ new_bottle_id: string }>(
      `/bottles/${encodeURIComponent(bottleId)}/copy-preview`,
      {
        method: 'POST',
      },
    )
  },

  cloneBottle(
    bottleId: string,
    registeredByUserCode: string,
    overrides?: CloneBottleOverrides,
  ) {
    return request<BottleMutation>(
      `/bottles/${encodeURIComponent(bottleId)}/copy`,
      {
        method: 'POST',
        body: JSON.stringify({
          registered_by_user_code: registeredByUserCode,
          ...overrides,
        }),
      },
    )
  },

  adjustBottleQuantity(
    bottleId: string,
    quantityValue: string,
    quantityUnit: string | undefined,
    reason: string,
  ) {
    return request<BottleMutation>(
      `/bottles/${encodeURIComponent(bottleId)}/quantity`,
      {
        method: 'POST',
        body: JSON.stringify({
          quantity_value: quantityValue,
          quantity_unit: quantityUnit || undefined,
          reason,
        }),
      },
    )
  },

  changeBottleLocationType(
    bottleId: string,
    locationType: string,
    reason: string,
  ) {
    return request<BottleMutation>(
      `/bottles/${encodeURIComponent(bottleId)}/location-type`,
      {
        method: 'POST',
        body: JSON.stringify({
          location_type: locationType,
          reason,
        }),
      },
    )
  },

  stagedBottles(limit = 100, offset = 0) {
    return request<Page<StagedBottle>>(
      withPage('/staged-bottles', limit, offset),
    )
  },

  allStagedBottles() {
    return getAllPages((limit, offset) =>
      this.stagedBottles(limit, offset),
    )
  },

  completeStagedBottle(
    stagingRowId: number,
    bottleId: string,
    locationType?: string,
  ) {
    return request<BottleMutation>(
      `/staged-bottles/${stagingRowId}/complete`,
      {
        method: 'POST',
        body: JSON.stringify({
          bottle_id: bottleId,
          location_type: locationType || undefined,
        }),
      },
    )
  },

  locations(limit = 200, offset = 0) {
    return request<Page<Location>>(withPage('/locations', limit, offset))
  },

  allLocations() {
    return getAllPages((limit, offset) =>
      request<Page<Location>>(withPage('/locations', limit, offset)),
    )
  },

  subLocations(
    limit = 200,
    offset = 0,
    parameters: {
      location_id?: number
      user_code?: string
      kind?: SubLocation['kind']
      scanner_label?: string
      bottle_id?: string
    } = {},
  ) {
    return request<Page<SubLocation>>(
      withPage('/sub-locations', limit, offset, parameters),
    )
  },

  allSubLocations(parameters: {
    location_id?: number
    user_code?: string
    kind?: SubLocation['kind']
    scanner_label?: string
    bottle_id?: string
  } = {}) {
    return getAllPages((limit, offset) =>
      this.subLocations(limit, offset, parameters),
    )
  },

  async subLocationByScannerLabel(label: string) {
    const scannerLabel = normalizeScannedBarcode(label)
    if (!scannerLabel) {
      throw new ApiError(400, 'Enter a sub-location barcode.')
    }
    const page = await this.subLocations(2, 0, {
      scanner_label: scannerLabel,
    })
    if (page.total === 0) {
      throw new ApiError(
        404,
        `Sub-location ${JSON.stringify(scannerLabel)} was not found.`,
      )
    }
    if (page.total > 1) {
      throw new ApiError(
        409,
        `Sub-location barcode ${JSON.stringify(scannerLabel)} is not unique.`,
      )
    }
    return page.items[0]
  },

  printSubLocationLabel(subLocationId: number) {
    return request<LabelPrintResponse>(
      `/sub-locations/${subLocationId}/label`,
      { method: 'POST' },
    )
  },

  locationTypes() {
    return request<LocationType[]>('/location-types')
  },

  users(limit = 200, offset = 0, includeInactive = false) {
    return request<Page<User>>(
      withPage('/users', limit, offset, {
        include_inactive: includeInactive || undefined,
      }),
    )
  },

  allUsers() {
    return getAllPages((limit, offset) => this.users(limit, offset))
  },

  allManagedUsers() {
    return getAllPages((limit, offset) =>
      this.users(limit, offset, true),
    )
  },

  createUser(payload: UserCreateRequest) {
    return request<User>('/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  setUserActive(userCode: string, isActive: boolean) {
    return request<User>(`/users/${encodeURIComponent(userCode)}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: isActive }),
    })
  },

  bottleFilterOptions() {
    return request<BottleFilterOptions>('/bottle-filter-options')
  },

  dataQuality() {
    return request<DataQuality>('/data-quality')
  },
}
