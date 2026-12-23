'use client'
// Screen 3: brand name, website and competitors. Saves one report row per user.
import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { supabaseBrowser } from '@/lib/supabase/client'
import { getMyReport } from '@/lib/report'
import { Steps } from '@/components/Steps'

export default function Brand() {
  const router = useRouter()
  const supabase = supabaseBrowser()
  const [reportId, setReportId] = useState<number | null>(null)
  const [brand, setBrand] = useState('')
  const [site, setSite] = useState('')
  const [comps, setComps] = useState<string[]>([])
  const [draft, setDraft] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    getMyReport(supabase)
      .then((r) => {
        if (r) { setReportId(r.id); setBrand(r.brand_name); setSite(r.website); setComps(r.competitors ?? []) }
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  function add(e: React.FormEvent) {
    e.preventDefault()
    const v = draft.trim()
    if (!v || comps.some((c) => c.toLowerCase() === v.toLowerCase())) return
    setComps([...comps, v]); setDraft('')
  }

  async function save() {
    if (!brand.trim() || !site.trim()) return setError('Brand name and website are both needed.')
    setSaving(true); setError('')
    const row = { brand_name: brand.trim(), website: site.trim(), competitors: comps }
    const { error } = reportId
      ? await supabase.from('report').update(row).eq('id', reportId)
      : await supabase.from('report').insert(row)
    setSaving(false)
    if (error) return setError(`Could not save: ${error.message}`)
    router.push('/upload')
  }

  return (
    <div style={{ minHeight: '100vh' }}>
      <Steps current={1} />
      <main style={{ maxWidth: 560, margin: '0 auto', padding: '48px 20px' }}>
        <h1 style={{ margin: '0 0 6px', fontSize: 26, fontWeight: 600 }}>Your brand</h1>
        <p className="muted" style={{ margin: '0 0 28px', fontSize: 15, lineHeight: 1.5 }}>We look for these names in Google AI Overviews.</p>

        {loading ? <p className="muted">Loading…</p> : (
          <div className="card" style={{ padding: 28, display: 'flex', flexDirection: 'column', gap: 22 }}>
            <div className="field">
              <label htmlFor="bn" className="label">Brand name</label>
              <input id="bn" className="inp" value={brand} onChange={(e) => setBrand(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="web" className="label">Website</label>
              <input id="web" className="inp" placeholder="acmerecorder.com" value={site} onChange={(e) => setSite(e.target.value)} />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <label htmlFor="comp" className="label">Competitors</label>
              <span className="muted" style={{ fontSize: 13, marginTop: -4 }}>We count how often each one is named instead of you.</span>
              <ul style={{ listStyle: 'none', margin: 0, padding: 0, border: '1px solid #E3E6EB', borderRadius: 8 }}>
                {comps.map((name) => (
                  <li key={name} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 8px 8px 14px', borderBottom: '1px solid #EEF0F3', fontSize: 15 }}>
                    <span>{name}</span>
                    <button className="chipx" type="button" aria-label={`Remove ${name}`} onClick={() => setComps(comps.filter((c) => c !== name))}>
                      <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 3l8 8M11 3l-8 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>
                    </button>
                  </li>
                ))}
                {comps.length === 0 && <li className="muted" style={{ padding: 14, fontSize: 14 }}>No competitors yet.</li>}
              </ul>
              <form onSubmit={add} style={{ display: 'flex', gap: 8 }}>
                <input id="comp" className="inp" placeholder="Competitor name" value={draft} onChange={(e) => setDraft(e.target.value)} />
                <button className="btn btn2" type="submit">Add</button>
              </form>
            </div>
          </div>
        )}

        {error && <p className="err" role="alert" style={{ marginTop: 16 }}>{error}</p>}
        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 24 }}>
          <button className="btn" type="button" onClick={save} disabled={loading || saving}>{saving ? 'Saving…' : 'Continue'}</button>
        </div>
      </main>
    </div>
  )
}
