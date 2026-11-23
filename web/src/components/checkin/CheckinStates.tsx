import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

type Tone = 'success' | 'neutral' | 'warning' | 'danger'

const tones: Record<Tone, string> = {
  success: 'border-emerald-600/20 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400',
  neutral: 'border-border bg-muted text-muted-foreground',
  warning: 'border-amber-600/20 bg-amber-500/10 text-amber-600 dark:text-amber-400',
  danger: 'border-destructive/20 bg-destructive/10 text-destructive',
}

/** A large, centered status panel for the phone check-in page. */
export function CheckinState({
  icon: Icon,
  tone,
  title,
  children,
}: {
  icon: LucideIcon
  tone: Tone
  title: string
  children?: ReactNode
}) {
  return (
    <div role="status" aria-live="polite" className="flex flex-col items-center gap-3 py-4 text-center">
      <span className={cn('flex size-16 items-center justify-center rounded-full border', tones[tone])}>
        <Icon className="size-8" aria-hidden />
      </span>
      <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
      {children && <div className="text-sm text-muted-foreground">{children}</div>}
    </div>
  )
}
