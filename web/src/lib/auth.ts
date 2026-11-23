import { createContext, useContext } from 'react'

export interface AuthSession {
  email: string
  userId: string
}

export interface AuthState {
  session: AuthSession | null
  /** True until the initial session (including a magic-link redirect) has been read. */
  loading: boolean
  /** Sends a 6-digit code (and magic link) to the email. */
  sendCode: (email: string, redirectTo?: string) => Promise<void>
  verifyCode: (email: string, code: string) => Promise<void>
  signOut: () => Promise<void>
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
