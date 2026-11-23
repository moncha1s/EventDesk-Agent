import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { AuthContext, type AuthSession, type AuthState } from '@/lib/auth'
import { getMockSession, onMockSessionChange, setMockSession } from '@/lib/mock-auth'
import { USE_MOCKS } from '@/lib/mock-mode'
import { supabase } from '@/lib/supabase'

const toSession = (s: { user: { id: string; email?: string | null } } | null): AuthSession | null =>
  s ? { email: s.user.email ?? '', userId: s.user.id } : null

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const [session, setSession] = useState<AuthSession | null>(() => (USE_MOCKS ? toSession(getMockSession()) : null))
  const [loading, setLoading] = useState(!USE_MOCKS)

  useEffect(() => {
    if (USE_MOCKS) return onMockSessionChange((s) => setSession(toSession(s)))
    // getSession also completes a magic-link redirect (detectSessionInUrl is on by default).
    supabase.auth.getSession().then(({ data }) => {
      setSession(toSession(data.session))
      setLoading(false)
    })
    const { data } = supabase.auth.onAuthStateChange((_event, s) => {
      setSession(toSession(s))
      setLoading(false)
    })
    return () => data.subscription.unsubscribe()
  }, [])

  // A different user means different data: drop everything cached for the previous one.
  // Only on an actual switch (not on first load, which would orphan the in-flight /api/me).
  const userId = session?.userId ?? null
  const prevUser = useRef<string | null | undefined>(undefined)
  useEffect(() => {
    if (prevUser.current !== undefined && prevUser.current !== userId) {
      qc.resetQueries({ queryKey: ['me'] })
    }
    prevUser.current = userId
  }, [userId, qc])

  const value = useMemo<AuthState>(
    () => ({
      session,
      loading,
      async sendCode(email, redirectTo) {
        if (USE_MOCKS) return
        const { error } = await supabase.auth.signInWithOtp({
          email,
          options: { emailRedirectTo: redirectTo ?? window.location.origin, shouldCreateUser: true },
        })
        if (error) throw error
      },
      async verifyCode(email, code) {
        if (USE_MOCKS) {
          if (!/^\d{6}$/.test(code)) throw new Error('Enter the 6-digit code')
          setMockSession(email.trim().toLowerCase())
          return
        }
        const { error } = await supabase.auth.verifyOtp({ email, token: code, type: 'email' })
        if (error) throw error
      },
      async signOut() {
        if (USE_MOCKS) setMockSession(null)
        else await supabase.auth.signOut()
        qc.clear()
      },
    }),
    [session, loading, qc],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
