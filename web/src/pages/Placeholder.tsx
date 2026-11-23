/** Temporary page body. WS4 replaces each route with the real screen from docs/IMPLEMENTATION_PLAN.md §3. */
export function Placeholder({ title }: { title: string }) {
  return (
    <div className="mx-auto max-w-6xl">
      <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
      <p className="mt-1 text-sm text-muted-foreground">Not built yet.</p>
    </div>
  )
}
