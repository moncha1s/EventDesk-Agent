import { cn } from '@/lib/utils'

/** The EventDesk mark: a gold dot on a quiet tile. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <span aria-hidden className={cn('inline-flex size-6 items-center justify-center rounded-md border bg-card', className)}>
      <span className="size-2 rounded-full bg-brand" />
    </span>
  )
}
