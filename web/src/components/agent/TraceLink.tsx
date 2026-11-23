import { Copy, ExternalLink } from 'lucide-react'
import { toast } from 'sonner'

/** VITE_LANGFUSE_TRACE_URL, e.g. https://us.cloud.langfuse.com/project/<project>/traces/{id} */
const template = import.meta.env.VITE_LANGFUSE_TRACE_URL as string | undefined

export function TraceLink({ traceId }: { traceId: string }) {
  if (template)
    return (
      <a
        href={template.replace('{id}', encodeURIComponent(traceId))}
        target="_blank"
        rel="noreferrer"
        className="inline-flex items-center gap-1 rounded-sm text-xs font-medium underline-offset-2 hover:underline focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none"
      >
        Langfuse trace <ExternalLink className="size-3" aria-hidden />
      </a>
    )
  return (
    <button
      type="button"
      title="Set VITE_LANGFUSE_TRACE_URL to link straight to Langfuse"
      onClick={() => navigator.clipboard.writeText(traceId).then(() => toast.success('Trace id copied'))}
      className="inline-flex items-center gap-1 rounded-sm font-mono text-xs text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none"
    >
      trace {traceId} <Copy className="size-3" aria-hidden />
    </button>
  )
}
