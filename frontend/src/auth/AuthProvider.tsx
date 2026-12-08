import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { api, clearToken, getStoredToken, storeToken } from '../api/client'
import type { Principal } from '../api/types'
import { AuthContext } from './context'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [principal, setPrincipal] = useState<Principal | null>(null)
  const [isCheckingSession, setIsCheckingSession] = useState(
    getStoredToken() !== null,
  )

  useEffect(() => {
    if (!getStoredToken()) {
      return
    }

    let active = true
    api
      .me()
      .then((identity) => {
        if (active) setPrincipal(identity)
      })
      .catch(() => {
        clearToken()
        if (active) setPrincipal(null)
      })
      .finally(() => {
        if (active) setIsCheckingSession(false)
      })
    return () => {
      active = false
    }
  }, [])

  const signIn = useCallback(async (username: string, password: string) => {
    try {
      const session = await api.login(username, password)
      storeToken(session.access_token)
      const identity: Principal = {
        user_code: session.user_code,
        role: session.role,
      }
      setPrincipal(identity)
      return identity
    } catch (error) {
      clearToken()
      setPrincipal(null)
      throw error
    }
  }, [])

  const signOut = useCallback(() => {
    clearToken()
    setPrincipal(null)
  }, [])

  const value = useMemo(
    () => ({ principal, isCheckingSession, signIn, signOut }),
    [principal, isCheckingSession, signIn, signOut],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
