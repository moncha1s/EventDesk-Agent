import { useId, useState, type FormEvent } from 'react'
import { ArrowLeft, Mail } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useAuth } from '@/lib/auth'
import { errorMessage } from '@/lib/errors'
import { USE_MOCKS } from '@/lib/mock-mode'
import { cn } from '@/lib/utils'

interface Props {
  /** Where the magic link in the email should land. Defaults to the current page. */
  redirectTo?: string
  onVerified?: () => void
  /** Bigger tap targets for the phone check-in page. */
  large?: boolean
}

export function OtpForm({ redirectTo, onVerified, large }: Props) {
  const { sendCode, verifyCode } = useAuth()
  const [step, setStep] = useState<'email' | 'code'>('email')
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const emailId = useId()
  const codeId = useId()
  const errorId = useId()

  const inputCls = cn(large && 'h-12 text-base')
  const buttonCls = cn('w-full', large && 'h-12 text-base')

  async function submitEmail(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await sendCode(email.trim(), redirectTo ?? window.location.href)
      setStep('code')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  async function submitCode(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await verifyCode(email.trim(), code.trim())
      onVerified?.()
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  const errorEl = error && (
    <p id={errorId} role="alert" className="text-sm text-destructive">
      {error}
    </p>
  )

  if (step === 'email') {
    return (
      <form onSubmit={submitEmail} className="flex flex-col gap-3" noValidate={false}>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={emailId}>Email</Label>
          <Input
            id={emailId}
            type="email"
            required
            autoComplete="email"
            autoFocus
            placeholder="you@school.edu"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-describedby={error ? errorId : undefined}
            className={inputCls}
          />
        </div>
        {errorEl}
        <Button type="submit" disabled={busy || !email} className={buttonCls}>
          <Mail />
          {busy ? 'Sending code…' : 'Email me a code'}
        </Button>
        {USE_MOCKS && (
          <p className="text-xs text-muted-foreground">Mock mode: any email works. Use one containing “officer” for the officer view.</p>
        )}
      </form>
    )
  }

  return (
    <form onSubmit={submitCode} className="flex flex-col gap-3">
      <p className="text-sm text-muted-foreground">
        We sent a 6-digit code to <span className="font-medium text-foreground">{email}</span>. You can also tap the link in that email.
      </p>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={codeId}>Verification code</Label>
        <Input
          id={codeId}
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="\d{6}"
          maxLength={6}
          required
          autoFocus
          placeholder="123456"
          value={code}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
          aria-describedby={error ? errorId : undefined}
          className={cn('tabular text-center tracking-[0.4em]', inputCls, large ? 'text-lg' : 'text-base')}
        />
      </div>
      {errorEl}
      <Button type="submit" disabled={busy || code.length !== 6} className={buttonCls}>
        {busy ? 'Verifying…' : 'Verify'}
      </Button>
      <div className="flex items-center justify-between text-xs text-muted-foreground">
        <button
          type="button"
          className="inline-flex items-center gap-1 rounded-sm hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none"
          onClick={() => {
            setStep('email')
            setCode('')
            setError(null)
          }}
        >
          <ArrowLeft className="size-3" /> Use a different email
        </button>
        {import.meta.env.DEV && !USE_MOCKS && (
          <a href="http://127.0.0.1:54324" target="_blank" rel="noreferrer" className="underline-offset-2 hover:text-foreground hover:underline">
            Open Mailpit
          </a>
        )}
        {USE_MOCKS && <span>Mock mode: any 6 digits</span>}
      </div>
    </form>
  )
}
