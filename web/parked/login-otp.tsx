// PARKED: email code (OTP) login. Not used right now; the app uses the email link instead.
// To bring it back: copy this file over app/login/page.tsx.
// It needs the Supabase "Magic Link" email template to show {{ .Token }}.
// Also in git history: commit 64a4559, web/app/login/page.tsx.
'use client'
// Screens 1 and 2: enter email, then the 6-digit code from the email.
import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { supabaseBrowser } from '@/lib/supabase/client'
import { Logo } from '@/components/Logo'

export default function Login() {
  const router = useRouter()
  const supabase = supabaseBrowser()
  const [step, setStep] = useState<'email' | 'code'>('email')
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [emailError, setEmailError] = useState('')
  const [wrong, setWrong] = useState(false)
  const [resent, setResent] = useState(false)
  const [busy, setBusy] = useState(false)

  async function sendCode(e: React.FormEvent) {
    e.preventDefault()
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) return setEmailError('Enter a valid email address.')
    setBusy(true)
    const { error } = await supabase.auth.signInWithOtp({ email: email.trim(), options: { shouldCreateUser: true } })
    setBusy(false)
    if (error) return setEmailError(`We couldn't send the code: ${error.message}`)
    setStep('code'); setCode(''); setWrong(false); setResent(false)
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    const { error } = await supabase.auth.verifyOtp({ email: email.trim(), token: code, type: 'email' })
    setBusy(false)
    if (error) return setWrong(true)
    router.replace('/')
    router.refresh()
  }

  async function resend() {
    const { error } = await supabase.auth.signInWithOtp({ email: email.trim(), options: { shouldCreateUser: true } })
    if (error) return setEmailError(`We couldn't send the code: ${error.message}`)
    setResent(true); setWrong(false); setCode('')
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '48px 20px', boxSizing: 'border-box' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 28 }}>
        <Logo size={28} />
        <span style={{ fontSize: 20, fontWeight: 700, letterSpacing: '-0.01em' }}>Citely</span>
      </div>

      <div className="card" style={{ width: '100%', maxWidth: 400, padding: 32, boxSizing: 'border-box' }}>
        {step === 'email' ? (
          <>
            <h1 style={{ margin: '0 0 6px', fontSize: 22, fontWeight: 600 }}>Sign up or log in</h1>
            <p className="muted" style={{ margin: '0 0 24px', fontSize: 14, lineHeight: 1.5 }}>We&apos;ll email you a 6-digit code. No password needed.</p>
            <form onSubmit={sendCode} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div className="field">
                <label htmlFor="email" className="label">Work email</label>
                <input id="email" className="inp" type="email" placeholder="you@company.com" autoComplete="email"
                  value={email} onChange={(e) => { setEmail(e.target.value); setEmailError('') }} />
                {emailError && <span className="err">{emailError}</span>}
              </div>
              <button className="btn" type="submit" disabled={busy}>{busy ? 'Sending…' : 'Send code'}</button>
            </form>
          </>
        ) : (
          <>
            <h1 style={{ margin: '0 0 6px', fontSize: 22, fontWeight: 600 }}>Check your email</h1>
            <p className="muted" style={{ margin: '0 0 24px', fontSize: 14, lineHeight: 1.5 }}>
              Enter the 6-digit code we sent to <strong style={{ color: '#15171C', fontWeight: 600 }}>{email.trim()}</strong>.
            </p>
            <form onSubmit={verify} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div className="field">
                <label htmlFor="otp" className="label">Code</label>
                <input id="otp" className="inp" inputMode="numeric" maxLength={6} placeholder="••••••" autoComplete="one-time-code"
                  style={{ letterSpacing: '0.5em', fontSize: 18, borderColor: wrong ? '#B42318' : undefined }}
                  value={code} onChange={(e) => { setCode(e.target.value.replace(/\D/g, '').slice(0, 6)); setWrong(false) }} />
                {wrong && <span className="err">That code doesn&apos;t match. Check the latest email or send a new code.</span>}
                {emailError && <span className="err">{emailError}</span>}
              </div>
              <button className="btn" type="submit" disabled={busy || !/^\d{6}$/.test(code)}>{busy ? 'Checking…' : 'Verify and continue'}</button>
              <div className="muted" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, fontSize: 14 }}>
                {resent ? <span>New code sent.</span> : <span>Didn&apos;t get it? <button className="lnk" type="button" onClick={resend}>Resend code</button></span>}
                <button className="lnk" type="button" onClick={() => { setStep('email'); setWrong(false); setCode(''); setEmailError('') }}>Change email</button>
              </div>
            </form>
          </>
        )}
      </div>
    </div>
  )
}
