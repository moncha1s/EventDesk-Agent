import { useSyncExternalStore } from 'react'

/**
 * Light/dark/system theme via the .dark class on <html> (shadcn tokens in index.css).
 * A tiny replacement for next-themes' provider, which renders an inline <script> that
 * React 19 warns about on the client.
 */
export type ThemeChoice = 'system' | 'light' | 'dark'

const KEY = 'eventdesk.theme'
const media = window.matchMedia('(prefers-color-scheme: dark)')
const listeners = new Set<() => void>()

function read(): ThemeChoice {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch {
    return 'system'
  }
}

let choice = read()

function apply() {
  const dark = choice === 'dark' || (choice === 'system' && media.matches)
  document.documentElement.classList.toggle('dark', dark)
  document.documentElement.style.colorScheme = dark ? 'dark' : 'light'
}

export function initTheme() {
  apply()
  media.addEventListener('change', apply)
}

export function setTheme(next: ThemeChoice) {
  choice = next
  try {
    localStorage.setItem(KEY, next)
  } catch {
    // Storage unavailable: the choice lasts for this page load.
  }
  apply()
  listeners.forEach((l) => l())
}

export function useThemeChoice(): ThemeChoice {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb)
      return () => listeners.delete(cb)
    },
    () => choice,
  )
}
