import type { ReactNode } from 'react'
import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'

export function StatTile({
  label,
  value,
  hint,
  loading,
  accent,
  className,
}: {
  label: string
  value: ReactNode
  hint?: ReactNode
  loading?: boolean
  accent?: boolean
  className?: string
}) {
  return (
    <div className={cn('min-w-0 rounded-lg border bg-card px-4 py-3', className)}>
      <p className="truncate text-xs text-muted-foreground">{label}</p>
      {loading ? (
        <Skeleton className="mt-2 h-7 w-16" />
      ) : (
        <p className={cn('tabular mt-1 text-2xl font-semibold tracking-tight', accent && 'text-brand')}>{value}</p>
      )}
      {hint && <p className="mt-0.5 truncate text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}
