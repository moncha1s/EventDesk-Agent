import { useId, useState } from 'react'
import { Check, Hash, Pencil, X } from 'lucide-react'
import { toast } from 'sonner'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { ApiError, errorMessage } from '@/lib/errors'
import { formatRelative } from '@/lib/format'
import { useApproveProposal, useRejectProposal, useReviseProposal } from '@/lib/queries'
import type { Delivery, ProposalStatus } from '@/lib/types'
import { cn } from '@/lib/utils'

/** The fields an approval card needs; a streamed proposal event or a full Proposal both fit. */
export interface ProposalLike {
  id: string
  channel_id: string
  body: string
  payload_sha256: string
  status?: ProposalStatus
  created_at?: string
  delivery?: Delivery | null
}

const MAX_BODY = 3000

function DeliveryNote({ status, delivery }: { status: ProposalStatus; delivery?: Delivery | null }) {
  if (status === 'sent')
    return (
      <p className="text-xs text-muted-foreground">
        Posted to Slack{delivery?.provider_ref ? <> · ts <span className="font-mono">{delivery.provider_ref}</span></> : null}
      </p>
    )
  if (status === 'failed') return <p className="text-xs text-destructive">Delivery failed: {delivery?.error ?? 'unknown error'}</p>
  if (status === 'unknown')
    return <p className="text-xs text-amber-700 dark:text-amber-400">{delivery?.error ?? 'Slack didn’t confirm delivery.'} Check the channel before retrying; EventDesk never re-sends automatically.</p>
  if (status === 'rejected') return <p className="text-xs text-muted-foreground">Rejected. Nothing was posted.</p>
  return null
}

/**
 * Shows the exact channel and message the agent wants to post. Approve sends exactly this
 * body (bound by payload_sha256); Edit creates a new proposal via /revise; Reject discards it.
 */
export function ProposalCard({ proposal: initial, className }: { proposal: ProposalLike; className?: string }) {
  const [p, setP] = useState<ProposalLike>(initial)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(initial.body)
  const approve = useApproveProposal()
  const reject = useRejectProposal()
  const revise = useReviseProposal()
  const editId = useId()
  const status = p.status ?? 'pending'
  const pending = status === 'pending'
  const busy = approve.isPending || reject.isPending || revise.isPending

  async function onApprove() {
    try {
      const res = await approve.mutateAsync({ id: p.id, payload_sha256: p.payload_sha256 })
      setP(res)
      if (res.status === 'sent') toast.success('Posted to Slack')
      else if (res.status === 'failed') toast.error('Slack rejected the message')
      else toast.warning('Delivery is unconfirmed')
    } catch (err) {
      toast.error(err instanceof ApiError && err.status === 409 ? `Not sent: ${err.message}` : errorMessage(err))
    }
  }

  async function onReject() {
    try {
      setP(await reject.mutateAsync(p.id))
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  async function onSaveEdit() {
    try {
      const next = await revise.mutateAsync({ id: p.id, body: draft.trim() })
      setP(next)
      setDraft(next.body)
      setEditing(false)
      toast.success('Saved as a new proposal. Review it, then approve.')
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <article
      aria-label="Slack post awaiting approval"
      className={cn('rounded-lg border bg-card', pending && 'border-brand/50 ring-1 ring-brand/20', className)}
    >
      <header className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
        <div className="flex min-w-0 items-center gap-2 text-sm">
          <span className="font-medium">Slack post</span>
          <span className="inline-flex items-center gap-0.5 rounded-md bg-muted px-1.5 py-0.5 font-mono text-xs" title="Channel (set by config, not the model)">
            <Hash className="size-3" aria-hidden />
            {p.channel_id}
          </span>
        </div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          {p.created_at && <span className="tabular">{formatRelative(p.created_at)}</span>}
          <StatusBadge status={status} />
        </div>
      </header>

      <div className="px-4 py-3">
        {editing ? (
          <div className="flex flex-col gap-1.5">
            <label htmlFor={editId} className="text-xs font-medium text-muted-foreground">
              Edit message (saving creates a new proposal; the old one is rejected)
            </label>
            <Textarea id={editId} value={draft} onChange={(e) => setDraft(e.target.value)} rows={6} maxLength={MAX_BODY} autoFocus className="font-mono text-[13px]" />
            <p className="tabular text-right text-xs text-muted-foreground">
              {draft.length}/{MAX_BODY}
            </p>
          </div>
        ) : (
          <pre className="font-sans text-sm leading-relaxed break-words whitespace-pre-wrap">{p.body}</pre>
        )}
        <div className="mt-2">
          <DeliveryNote status={status} delivery={p.delivery} />
        </div>
      </div>

      {pending && (
        <footer className="flex flex-wrap items-center justify-between gap-2 border-t bg-muted/40 px-4 py-2.5">
          <span className="font-mono text-[11px] text-muted-foreground" title={`payload_sha256 ${p.payload_sha256}`}>
            sha256 {p.payload_sha256.slice(0, 12)}…
          </span>
          {editing ? (
            <div className="flex gap-2">
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => { setEditing(false); setDraft(p.body) }}>
                Cancel
              </Button>
              <Button size="sm" disabled={busy || !draft.trim() || draft.trim() === p.body} onClick={onSaveEdit}>
                {revise.isPending ? 'Saving…' : 'Save as new proposal'}
              </Button>
            </div>
          ) : (
            <div className="flex gap-2">
              <Button size="sm" variant="ghost" disabled={busy} onClick={onReject}>
                <X /> Reject
              </Button>
              <Button size="sm" variant="outline" disabled={busy} onClick={() => setEditing(true)}>
                <Pencil /> Edit
              </Button>
              <Button size="sm" className="bg-brand text-brand-foreground hover:bg-brand/85" disabled={busy} onClick={onApprove}>
                <Check /> {approve.isPending ? 'Sending…' : 'Approve & send'}
              </Button>
            </div>
          )}
        </footer>
      )}
    </article>
  )
}
