import { useId, type FormEvent } from 'react'
import { CornerDownLeft, Square } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'

const EXAMPLES = [
  'Close out yesterday’s event and draft a Slack recap.',
  'How many people came to the Python Workshop II?',
  'What’s on the calendar in the next two weeks?',
]

export function TaskInput({
  value,
  onChange,
  onSubmit,
  onStop,
  running,
}: {
  value: string
  onChange: (v: string) => void
  onSubmit: () => void
  onStop: () => void
  running: boolean
}) {
  const id = useId()
  const hint = `${id}-hint`

  function submit(e: FormEvent) {
    e.preventDefault()
    if (value.trim() && !running) onSubmit()
  }

  return (
    <form onSubmit={submit} className="rounded-lg border bg-card focus-within:ring-2 focus-within:ring-ring/40">
      <label htmlFor={id} className="sr-only">
        Task for the agent
      </label>
      <Textarea
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) submit(e)
        }}
        rows={3}
        placeholder="Ask EventDesk to close out an event, check attendance, or look at the calendar…"
        aria-describedby={hint}
        className="resize-none border-0 bg-transparent shadow-none focus-visible:ring-0 dark:bg-transparent"
      />
      <div className="flex flex-wrap items-center justify-between gap-2 border-t px-3 py-2">
        <div id={hint} className="flex min-w-0 flex-wrap gap-1.5">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              disabled={running}
              onClick={() => onChange(ex)}
              className="max-w-full truncate rounded-md border px-2 py-0.5 text-xs text-muted-foreground transition-colors duration-150 hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none disabled:opacity-50"
            >
              {ex}
            </button>
          ))}
        </div>
        {running ? (
          <Button type="button" size="sm" variant="outline" onClick={onStop}>
            <Square /> Stop
          </Button>
        ) : (
          <Button type="submit" size="sm" disabled={!value.trim()} className="bg-brand text-brand-foreground hover:bg-brand/85">
            Run <CornerDownLeft />
            <span className="sr-only">(Ctrl or Command + Enter)</span>
          </Button>
        )}
      </div>
    </form>
  )
}
