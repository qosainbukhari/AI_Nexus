import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import {
  api,
  clearTokens,
  getRefreshToken,
  hasStoredSession,
  refreshSession,
  setSessionEndedHandler,
  storeTokens,
} from '../api/client'
import type { TokenPair, User } from '../api/types'

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (name: string, email: string, password: string) => Promise<void>
  completeLogin: (tokens: TokenPair) => Promise<void>
  logout: () => Promise<void>
  logoutAll: () => Promise<void>
  reloadUser: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const reloadUser = useCallback(async () => {
    setUser(await api<User>('/users/me'))
  }, [])

  useEffect(() => {
    setSessionEndedHandler(() => setUser(null))

    // Restore the session after a page reload.
    const restore = async () => {
      try {
        if (hasStoredSession() && (await refreshSession())) await reloadUser()
      } catch {
        setUser(null)
      } finally {
        setLoading(false)
      }
    }
    void restore()
  }, [reloadUser])

  const completeLogin = useCallback(
    async (tokens: TokenPair) => {
      storeTokens(tokens)
      await reloadUser()
    },
    [reloadUser],
  )

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await api<TokenPair>('/auth/login', {
        method: 'POST',
        body: { email, password },
        auth: false,
      })
      await completeLogin(tokens)
    },
    [completeLogin],
  )

  const register = useCallback(
    async (name: string, email: string, password: string) => {
      await api('/auth/register', { method: 'POST', body: { name, email, password }, auth: false })
      await login(email, password)
    },
    [login],
  )

  const logout = useCallback(async () => {
    const refreshToken = getRefreshToken()
    try {
      if (refreshToken) await api('/auth/logout', { method: 'POST', body: { refresh_token: refreshToken } })
    } finally {
      clearTokens()
      setUser(null)
    }
  }, [])

  const logoutAll = useCallback(async () => {
    try {
      await api('/auth/logout-all', { method: 'POST' })
    } finally {
      clearTokens()
      setUser(null)
    }
  }, [])

  const value = useMemo(
    () => ({ user, loading, login, register, completeLogin, logout, logoutAll, reloadUser }),
    [user, loading, login, register, completeLogin, logout, logoutAll, reloadUser],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
