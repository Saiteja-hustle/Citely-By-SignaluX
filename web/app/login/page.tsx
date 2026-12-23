'use client'
// Screen 1: enter email, we send a sign-in link. Clicking it lands on
// /auth/callback, which signs the user in.
// The email code (OTP) version is parked in web/parked/login-otp.tsx.
import { useEffect, useState } from 'react'
import { supabaseBrowser } from '@/lib/supabase/client'
import { Logo } from '@/components/Logo'

export default function Login() {
  const supabase = supabaseBrowser()
  const [email, setEmail] = useState('')
  const [emailError, setEmailError] = useState('')
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  // /auth/callback sends people back here with ?error=link if the link failed.
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get('error')) {
      setEmailError('That link did not work. It may have expired or been used already. Send a new one.')
    }
  }, [])

  async function sendLink(e: React.FormEvent) {
    e.preventDefault()
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) return setEmailError('Enter a valid email address.')
    setBusy(true)
    const { error } = await supabase.auth.signInWithOtp({
      email: email.trim(),
      options: { shouldCreateUser: true, emailRedirectTo: `${window.location.origin}/auth/callback` },
    })
    setBusy(false)
    if (error) return setEmailError(`We couldn't send the link: ${error.message}`)
    setSent(true)
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '48px 20px', boxSizing: 'border-box' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 28 }}>
        <Logo size={28} />
        <span style={{ fontSize: 20, fontWeight: 700, letterSpacing: '-0.01em' }}>Citely</span>
      </div>

      <div className="card" style={{ width: '100%', maxWidth: 400, padding: 32, boxSizing: 'border-box' }}>
        {sent ? (
          <>
            <h1 style={{ margin: '0 0 6px', fontSize: 22, fontWeight: 600 }}>Check your email</h1>
            <p className="muted" style={{ margin: 0, fontSize: 14, lineHeight: 1.5 }}>Check your email and click the link.</p>
          </>
        ) : (
          <>
            <h1 style={{ margin: '0 0 6px', fontSize: 22, fontWeight: 600 }}>Sign up or log in</h1>
            <p className="muted" style={{ margin: '0 0 24px', fontSize: 14, lineHeight: 1.5 }}>We&apos;ll email you a sign-in link. No password needed.</p>
            <form onSubmit={sendLink} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div className="field">
                <label htmlFor="email" className="label">Work email</label>
                <input id="email" className="inp" type="email" placeholder="you@company.com" autoComplete="email"
                  value={email} onChange={(e) => { setEmail(e.target.value); setEmailError('') }} />
                {emailError && <span className="err">{emailError}</span>}
              </div>
              <button className="btn" type="submit" disabled={busy}>{busy ? 'Sending…' : 'Send link'}</button>
            </form>
          </>
        )}
      </div>
    </div>
  )
}
