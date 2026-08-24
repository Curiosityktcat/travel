import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

export type MemberRole = 'owner' | 'member' | 'viewer'

export interface Membership {
  tripId: string
  role: MemberRole
  family: 'A' | 'B' | null
  nickname: string | null
  color: string | null
}

export interface AuthUser {
  id: string
  email: string
  displayName: string
  color: string | null
  mustChangePassword: boolean
  emailVerified: boolean
  memberships: Membership[]
}

interface AuthValue {
  user: AuthUser | null
  loading: boolean
  refresh: () => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [loading, setLoading] = useState(true)
  const refresh = useCallback(async () => {
    try {
      const response = await fetch('/api/auth/me', { credentials: 'same-origin' })
      setUser(response.ok ? (await response.json() as { user: AuthUser }).user : null)
    } catch {
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])
  const logout = useCallback(async () => {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' })
    setUser(null)
    // 旧 service worker 可能留有登录期页面，登出时清理可避免共用设备离线回放。
    if ('caches' in window) await Promise.all((await caches.keys()).map((key) => caches.delete(key)))
  }, [])
  useEffect(() => { void refresh() }, [refresh])
  const value = useMemo(() => ({ user, loading, refresh, logout }), [loading, logout, refresh, user])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth 必须在 AuthProvider 内使用')
  return value
}
