import { useRef } from 'react'
import { Copy, Download, ExternalLink } from 'lucide-react'
import { QRCodeCanvas } from 'qrcode.react'
import { toast } from 'sonner'
import { Section } from '@/components/common/Section'
import { Button } from '@/components/ui/button'

const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')

export function QrCard({ url, title }: { url: string; title: string }) {
  const wrap = useRef<HTMLDivElement>(null)

  function download() {
    const canvas = wrap.current?.querySelector('canvas')
    if (!canvas) return
    const a = document.createElement('a')
    a.href = canvas.toDataURL('image/png')
    a.download = `${slug(title) || 'event'}-checkin-qr.png`
    a.click()
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      toast.success('Check-in link copied')
    } catch {
      toast.error('Couldn’t copy. Select the link and copy it manually.')
    }
  }

  return (
    <Section title="Check-in QR" description="Members scan this to check in">
      <div className="flex flex-col items-center gap-3">
        {/* Always dark-on-white so phones can scan it in dark mode too. */}
        <div ref={wrap} className="rounded-lg border bg-white p-3">
          <QRCodeCanvas value={url} size={512} marginSize={1} level="M" title={`QR code for ${title} check-in`} style={{ width: 176, height: 176 }} />
        </div>
        <p className="w-full truncate text-center font-mono text-xs text-muted-foreground" title={url}>
          {url}
        </p>
        <div className="grid w-full grid-cols-3 gap-2">
          <Button variant="outline" size="sm" onClick={download}>
            <Download /> PNG
          </Button>
          <Button variant="outline" size="sm" onClick={copy}>
            <Copy /> Copy
          </Button>
          <a href={url} target="_blank" rel="noreferrer" className="inline-flex h-7 items-center justify-center gap-1 rounded-md border px-2.5 text-[0.8rem] font-medium transition-colors duration-150 outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 dark:border-input dark:bg-input/30 [&_svg]:size-3.5">
            <ExternalLink /> Open
          </a>
        </div>
      </div>
    </Section>
  )
}
