/** Display helpers. All times render in the org timezone (CONTRACTS.md: America/New_York). */
export const ORG_TZ = 'America/New_York'

const fmt = (opts: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('en-US', { timeZone: ORG_TZ, ...opts })

const dateFmt = fmt({ month: 'short', day: 'numeric', year: 'numeric' })
const shortDateFmt = fmt({ month: 'short', day: 'numeric' })
const weekdayFmt = fmt({ weekday: 'short', month: 'short', day: 'numeric' })
const timeFmt = fmt({ hour: 'numeric', minute: '2-digit' })
const monthFmt = new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' })

export const formatDate = (iso: string) => dateFmt.format(new Date(iso))
export const formatShortDate = (iso: string) => shortDateFmt.format(new Date(iso))
export const formatWeekday = (iso: string) => weekdayFmt.format(new Date(iso))
export const formatTime = (iso: string) => timeFmt.format(new Date(iso))
export const formatDateTime = (iso: string) => `${formatShortDate(iso)}, ${formatTime(iso)}`
export const formatTimeRange = (start: string, end: string) => `${formatTime(start)} – ${formatTime(end)}`

/** "2026-11" -> "Nov" */
export const formatMonth = (ym: string) => monthFmt.format(new Date(`${ym}-01T00:00:00Z`))

export function formatRelative(iso: string, now = Date.now()) {
  const diff = new Date(iso).getTime() - now
  const abs = Math.abs(diff)
  const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
  if (abs < 60_000) return 'just now'
  if (abs < 3_600_000) return rtf.format(Math.round(diff / 60_000), 'minute')
  if (abs < 86_400_000) return rtf.format(Math.round(diff / 3_600_000), 'hour')
  if (abs < 7 * 86_400_000) return rtf.format(Math.round(diff / 86_400_000), 'day')
  return formatDate(iso)
}

export const formatPercent = (ratio: number) => `${Math.round(ratio * 100)}%`
export const formatMs = (ms: number | null | undefined) =>
  ms == null ? '—' : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`
export const formatTokens = (n: number | null | undefined) => (n == null ? '—' : n.toLocaleString('en-US'))

export const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join('')

/** Value for <input type="datetime-local"> in the browser's local time. */
export function toLocalInput(d: Date) {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}
