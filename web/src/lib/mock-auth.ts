/**
 * Fake auth for VITE_USE_MOCKS=true. Any email and any 6-digit code sign in.
 * Emails containing "officer" get the officer role; everything else is a member.
 */
export interface MockSession {
  access_token: string
  user: { id: string; email: string }
}

const KEY = 'eventdesk.mockSession'
const listeners = new Set<(s: MockSession | null) => void>()

function read(): MockSession | null {
  try {
    const raw = localStorage.getItem(KEY)
    return raw ? (JSON.parse(raw) as MockSession) : null
  } catch {
    return null
  }
}

export function getMockSession(): MockSession | null {
  return read()
}

export function setMockSession(email: string | null) {
  const session = email
    ? { access_token: `mock.${btoa(email)}`, user: { id: `mock-${email}`, email } }
    : null
  try {
    if (session) localStorage.setItem(KEY, JSON.stringify(session))
    else localStorage.removeItem(KEY)
  } catch {
    // Storage unavailable: the session lasts until reload.
  }
  listeners.forEach((l) => l(session))
}

export function onMockSessionChange(cb: (s: MockSession | null) => void) {
  listeners.add(cb)
  return () => {
    listeners.delete(cb)
  }
}

export function mockEmailIsOfficer(email: string | undefined) {
  return !!email && email.toLowerCase().includes('officer')
}
