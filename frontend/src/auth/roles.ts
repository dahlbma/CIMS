import type { Role } from '../api/types'

export function isAdminRole(role: Role | null | undefined): boolean {
  return role === 'ADMIN' || role === 'SUPERUSER'
}

export function isSuperuserRole(role: Role | null | undefined): boolean {
  return role === 'SUPERUSER'
}
