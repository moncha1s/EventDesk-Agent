import type { ReactNode } from 'react'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'

type Tone = 'neutral' | 'success' | 'warning' | 'danger' | 'brand' | 'info'

const tones: Record<Tone, string> = {
  neutral: 'border-border bg-muted text-muted-foreground',
  success: 'border-emerald-600/20 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400',
  warning: 'border-amber-600/20 bg-amber-500/10 text-amber-700 dark:text-amber-400',
  danger: 'border-destructive/20 bg-destructive/10 text-destructive',
  brand: 'border-brand/30 bg-brand/15 text-foreground',
  info: 'border-sky-600/20 bg-sky-500/10 text-sky-700 dark:text-sky-400',
}

const toneFor: Record<string, Tone> = {
  // events
  scheduled: 'info',
  completed: 'neutral',
  cancelled: 'danger',
  // proposals
  pending: 'brand',
  approved: 'info',
  rejected: 'neutral',
  sent: 'success',
  failed: 'danger',
  unknown: 'warning',
  // runs
  running: 'info',
  partial: 'warning',
  needs_clarification: 'warning',
  ok: 'success',
  error: 'danger',
}

const labels: Record<string, string> = { needs_clarification: 'needs clarification', unknown: 'delivery unknown' }

export function StatusBadge({ status, tone, className, children }: { status: string; tone?: Tone; className?: string; children?: ReactNode }) {
  return (
    <Badge variant="outline" className={cn('rounded-md font-normal capitalize', tones[tone ?? toneFor[status] ?? 'neutral'], className)}>
      {children ?? labels[status] ?? status.replace(/_/g, ' ')}
    </Badge>
  )
}
