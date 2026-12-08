import { createContext, useContext } from 'react'
import type { Principal } from '../api/types'

export type AuthContextValue = {
  principal: Principal | null
  isCheckingSession: boolean
  signIn: (username: string, password: string) => Promise<Principal>
  signOut: () => void
}

export const AuthContext = createContext<AuthContextValue | undefined>(
  undefined,
)

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider.')
  }
  return context
}
