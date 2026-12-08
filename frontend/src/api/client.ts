import type {
  Bottle,
  BottleEvent,
  BottleFilterOptions,
  BottleFilters,
  Compound,
  DataQuality,
  Location,
  LocationType,
  LoginResponse,
  Page,
  Principal,
  SubLocation,
} from './types'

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

  compounds(limit = 25, offset = 0, search?: string) {
    return request<Page<Compound>>(
      withPage('/compounds', limit, offset, { search }),
    )
  },

  compound(cimsId: number) {
    return request<Compound>(`/compounds/${cimsId}`)
  },

  structureImage: structureImageBlob,

  compoundBottles(cimsId: number, limit = 100, offset = 0) {
    return request<Page<Bottle>>(
      withPage(`/compounds/${cimsId}/bottles`, limit, offset),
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
    return request<Bottle>(`/bottles/${encodeURIComponent(bottleId)}`)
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
    bottle_id?: string
  } = {}) {
    return getAllPages((limit, offset) =>
      this.subLocations(limit, offset, parameters),
    )
  },

  locationTypes() {
    return request<LocationType[]>('/location-types')
  },

  bottleFilterOptions() {
    return request<BottleFilterOptions>('/bottle-filter-options')
  },

  dataQuality() {
    return request<DataQuality>('/data-quality')
  },
}
