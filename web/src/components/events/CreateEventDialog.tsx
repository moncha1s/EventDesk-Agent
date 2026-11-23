import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { errorMessage } from '@/lib/errors'
import { formatTime, toLocalInput } from '@/lib/format'
import { useCreateEvent } from '@/lib/queries'
import type { Resource } from '@/lib/types'

const MIN = 60_000

/** Next half hour, at least 1 hour from now. */
function defaultStart() {
  const d = new Date(Date.now() + 60 * MIN)
  d.setMinutes(d.getMinutes() < 30 ? 30 : 60, 0, 0)
  return d
}

function Field({ label, children, htmlFor, hint }: { label: string; htmlFor: string; children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}

function EventForm({ onDone }: { onDone: () => void }) {
  const id = useId()
  const navigate = useNavigate()
  const create = useCreateEvent()
  const [title, setTitle] = useState('')
  const [location, setLocation] = useState('')
  const [description, setDescription] = useState('')
  const [start, setStart] = useState(() => toLocalInput(defaultStart()))
  const [duration, setDuration] = useState(90)
  const [customWindow, setCustomWindow] = useState(false)
  const [opens, setOpens] = useState('')
  const [closes, setCloses] = useState('')
  const [resources, setResources] = useState<Resource[]>([])
  const [error, setError] = useState<string | null>(null)

  const startDate = start ? new Date(start) : null
  const valid = !!title.trim() && !!startDate && !Number.isNaN(startDate.getTime()) && duration > 0
  const defaultOpens = startDate ? new Date(startDate.getTime() - 30 * MIN) : null
  const defaultCloses = startDate ? new Date(startDate.getTime() + 120 * MIN) : null

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!valid || !startDate) return
    setError(null)
    try {
      const ev = await create.mutateAsync({
        title: title.trim(),
        location: location.trim() || undefined,
        description: description.trim() || undefined,
        starts_at: startDate.toISOString(),
        ends_at: new Date(startDate.getTime() + duration * MIN).toISOString(),
        // Omitted -> the backend applies the contract defaults (30 min before, 2 h after start).
        checkin_opens_at: customWindow && opens ? new Date(opens).toISOString() : undefined,
        checkin_closes_at: customWindow && closes ? new Date(closes).toISOString() : undefined,
        resources: resources.filter((r) => r.label.trim() && r.url.trim()),
      })
      toast.success(`Created ${ev.title}`)
      onDone()
      navigate(`/events/${ev.id}`)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field label="Title" htmlFor={`${id}-title`}>
        <Input id={`${id}-title`} required autoFocus value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Demo Workshop" />
      </Field>
      <div className="grid gap-4 sm:grid-cols-[1fr_7rem]">
        <Field label="Starts" htmlFor={`${id}-start`}>
          <Input id={`${id}-start`} type="datetime-local" required value={start} onChange={(e) => setStart(e.target.value)} />
        </Field>
        <Field label="Duration (min)" htmlFor={`${id}-dur`}>
          <Input id={`${id}-dur`} type="number" min={15} step={15} value={duration} onChange={(e) => setDuration(Number(e.target.value))} className="tabular" />
        </Field>
      </div>
      <Field label="Location" htmlFor={`${id}-loc`}>
        <Input id={`${id}-loc`} value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Levine 307" />
      </Field>
      <Field label="Description" htmlFor={`${id}-desc`}>
        <Textarea id={`${id}-desc`} rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>

      <div className="rounded-lg border p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-sm font-medium">Check-in window</p>
            <p className="tabular text-xs text-muted-foreground">
              {customWindow ? 'Custom' : defaultOpens && defaultCloses ? `${formatTime(defaultOpens.toISOString())} – ${formatTime(defaultCloses.toISOString())} (30 min before to 2 h after start)` : '—'}
            </p>
          </div>
          <Button
            type="button"
            size="xs"
            variant="ghost"
            aria-expanded={customWindow}
            onClick={() => {
              if (!customWindow && defaultOpens && defaultCloses) {
                setOpens(toLocalInput(defaultOpens))
                setCloses(toLocalInput(defaultCloses))
              }
              setCustomWindow(!customWindow)
            }}
          >
            {customWindow ? 'Use default' : 'Customize'}
          </Button>
        </div>
        {customWindow && (
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <Field label="Opens" htmlFor={`${id}-open`}>
              <Input id={`${id}-open`} type="datetime-local" value={opens} onChange={(e) => setOpens(e.target.value)} />
            </Field>
            <Field label="Closes" htmlFor={`${id}-close`}>
              <Input id={`${id}-close`} type="datetime-local" value={closes} onChange={(e) => setCloses(e.target.value)} />
            </Field>
          </div>
        )}
      </div>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-sm font-medium">Resources</legend>
        {resources.map((r, i) => (
          <div key={i} className="flex gap-2">
            <Input aria-label={`Resource ${i + 1} label`} placeholder="Slides" value={r.label} onChange={(e) => setResources(resources.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} className="w-28 shrink-0" />
            <Input aria-label={`Resource ${i + 1} URL`} type="url" placeholder="https://…" value={r.url} onChange={(e) => setResources(resources.map((x, j) => (j === i ? { ...x, url: e.target.value } : x)))} />
            <Button type="button" variant="ghost" size="icon" aria-label={`Remove resource ${i + 1}`} onClick={() => setResources(resources.filter((_, j) => j !== i))}>
              <Trash2 />
            </Button>
          </div>
        ))}
        <Button type="button" variant="outline" size="sm" className="self-start" onClick={() => setResources([...resources, { label: resources.length ? '' : 'Slides', url: '' }])}>
          <Plus /> Add link
        </Button>
      </fieldset>

      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={!valid || create.isPending}>
          {create.isPending ? 'Creating…' : 'Create event'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function CreateEventDialog() {
  const [open, setOpen] = useState(false)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button size="sm" />}>
        <Plus /> New event
      </DialogTrigger>
      <DialogContent className="max-h-[calc(100svh-2rem)] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>New event</DialogTitle>
          <DialogDescription>EventDesk makes a QR check-in link for it.</DialogDescription>
        </DialogHeader>
        {open && <EventForm onDone={() => setOpen(false)} />}
      </DialogContent>
    </Dialog>
  )
}
