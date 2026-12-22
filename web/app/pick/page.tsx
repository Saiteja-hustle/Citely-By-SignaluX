'use client'
// Screen 5: sort and tick queries, or type your own, then Track.
// Track sets keyword.tracked to true for ticked rows and false for the rest.
// Phase 1 stops after this save.
import { useEffect, useMemo, useState } from 'react'
import { supabaseBrowser } from '@/lib/supabase/client'
import { getMyReport, reportName, type Report } from '@/lib/report'
import { Steps } from '@/components/Steps'

type Row = {
  id: number | null // null = typed by you, not saved yet
  keyword: string
  impressions: number | null
  clicks: number | null
  ctr: number | null
  position: number | null
}
type Key = 'keyword' | 'impressions' | 'clicks' | 'ctr' | 'position'

const fmt = (n: number | null) => (n == null ? '—' : n.toLocaleString('en-US'))

export default function Pick() {
  const supabase = supabaseBrowser()
  const [report, setReport] = useState<Report | null>(null)
  const [rows, setRows] = useState<Row[]>([])
  const [sel, setSel] = useState<Record<string, boolean>>({})
  const [query, setQuery] = useState('')
  const [draft, setDraft] = useState('')
  const [sortKey, setSortKey] = useState<Key>('impressions')
  const [dir, setDir] = useState<1 | -1>(-1)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState<number | null>(null)

  async function load() {
    const r = await getMyReport(supabase)
    if (!r) { window.location.href = '/brand'; return }
    setReport(r)
    const { data, error } = await supabase
      .from('keyword')
      .select('id, keyword, impressions, clicks, ctr, position, tracked')
      .eq('report_id', r.id)
    if (error) throw error
    setRows(data.map(({ tracked, ...row }) => row))
    setSel(Object.fromEntries(data.filter((d) => d.tracked).map((d) => [d.keyword, true])))
  }

  useEffect(() => {
    load().catch((e) => setError(e.message)).finally(() => setLoading(false))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const shown = useMemo(() => {
    const q = query.toLowerCase()
    const val = (r: Row) => (sortKey === 'keyword' ? r.keyword.toLowerCase() : r[sortKey] ?? -Infinity)
    return rows
      .filter((r) => r.keyword.toLowerCase().includes(q))
      .sort((a, b) => { const x = val(a), y = val(b); return (x > y ? 1 : x < y ? -1 : 0) * dir })
  }, [rows, query, sortKey, dir])

  const count = rows.filter((r) => sel[r.keyword]).length
  const allOn = shown.length > 0 && shown.every((r) => sel[r.keyword])

  function sortBy(k: Key) {
    if (k === sortKey) setDir(dir === 1 ? -1 : 1)
    else { setSortKey(k); setDir(k === 'keyword' || k === 'position' ? 1 : -1) }
  }
  const arrow = (k: Key) => (k === sortKey ? (dir === 1 ? '↑' : '↓') : '')

  function toggle(k: string) { setSel({ ...sel, [k]: !sel[k] }); setSaved(null) }
  function toggleAll() {
    const next = { ...sel }
    shown.forEach((r) => { next[r.keyword] = !allOn })
    setSel(next); setSaved(null)
  }

  function addOwn(e: React.FormEvent) {
    e.preventDefault()
    const v = draft.trim()
    if (!v) return
    const existing = rows.find((r) => r.keyword.toLowerCase() === v.toLowerCase())
    if (existing) { setSel({ ...sel, [existing.keyword]: true }) }
    else {
      setRows([...rows, { id: null, keyword: v, impressions: null, clicks: null, ctr: null, position: null }])
      setSel({ ...sel, [v]: true })
    }
    setDraft(''); setQuery(''); setSaved(null)
  }

  async function track() {
    if (!report) return
    setSaving(true); setError('')
    try {
      // 1. Your own typed prompts that are ticked: save them as tracked.
      const own = rows.filter((r) => r.id == null && sel[r.keyword])
      if (own.length) {
        const { error } = await supabase.from('keyword').insert(
          own.map((r) => ({ report_id: report.id, report_name: reportName(report.id), keyword: r.keyword, tracked: true }))
        )
        if (error) throw error
      }
      // 2. Ticked uploaded rows: tracked on.
      const onIds = rows.filter((r) => r.id != null && sel[r.keyword]).map((r) => r.id as number)
      for (let i = 0; i < onIds.length; i += 300) {
        const { error } = await supabase.from('keyword').update({ tracked: true }).in('id', onIds.slice(i, i + 300))
        if (error) throw error
      }
      // 3. Everything else in this report: tracked off.
      const offIds = rows.filter((r) => r.id != null && !sel[r.keyword]).map((r) => r.id as number)
      for (let i = 0; i < offIds.length; i += 300) {
        const { error } = await supabase.from('keyword').update({ tracked: false }).in('id', offIds.slice(i, i + 300))
        if (error) throw error
      }
      await load()
      setSaved(onIds.length + own.length)
    } catch (e) {
      setError(`Could not save: ${e instanceof Error ? e.message : String(e)}`)
    } finally {
      setSaving(false)
    }
  }

  const th = (k: Key, label: string, right = true) => (
    <th scope="col" className={right ? 'num' : undefined}>
      <button className="sb" type="button" onClick={() => sortBy(k)}>{label} <span aria-hidden="true">{arrow(k)}</span></button>
    </th>
  )

  return (
    <div style={{ minHeight: '100vh' }}>
      <Steps current={3} />
      <main style={{ maxWidth: 1040, margin: '0 auto', padding: '40px 20px 32px' }}>
        <h1 style={{ margin: '0 0 6px', fontSize: 26, fontWeight: 600 }}>Pick the searches to track</h1>
        <p className="muted" style={{ margin: '0 0 24px', fontSize: 15, lineHeight: 1.5 }}>
          We check each one in Google and see if the AI Overview names {report?.brand_name ?? 'your brand'}.
        </p>

        <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12, marginBottom: 12 }}>
          <div style={{ flex: '1 1 260px', maxWidth: 360 }}>
            <input className="inp" style={{ height: 40, fontSize: 14 }} aria-label="Search queries" placeholder="Search queries"
              value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          <form onSubmit={addOwn} style={{ display: 'flex', gap: 8, flex: '1 1 320px', maxWidth: 440 }}>
            <input className="inp" style={{ flex: 1, minWidth: 0, height: 40, fontSize: 14 }} aria-label="Add your own prompt" placeholder="Add your own prompt"
              value={draft} onChange={(e) => setDraft(e.target.value)} />
            <button className="btn btn2" type="submit" style={{ height: 40, fontSize: 14 }}>Add prompt</button>
          </form>
        </div>

        <div className="card" style={{ maxHeight: 560, overflow: 'auto' }}>
          {loading ? <p className="muted" style={{ padding: 32, textAlign: 'center' }}>Loading…</p> : (
            <table className="t" style={{ minWidth: 640 }}>
              <thead><tr>
                <th scope="col" style={{ width: '6%' }}><input className="ck" type="checkbox" aria-label="Select all shown" checked={allOn} onChange={toggleAll} /></th>
                {th('keyword', 'Query', false)}
                {th('impressions', 'Impressions')}
                {th('clicks', 'Clicks')}
                {th('ctr', 'CTR')}
                {th('position', 'Position')}
              </tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.keyword} style={sel[r.keyword] ? { background: '#F5F7FE' } : undefined}>
                    <td><input className="ck" type="checkbox" aria-label={`Track ${r.keyword}`} checked={!!sel[r.keyword]} onChange={() => toggle(r.keyword)} /></td>
                    <td><span style={{ fontWeight: 500 }}>{r.keyword}</span>{r.impressions == null && r.clicks == null && <span className="pill">Added by you</span>}</td>
                    <td className="num">{fmt(r.impressions)}</td>
                    <td className="num">{fmt(r.clicks)}</td>
                    <td className="num">{r.ctr == null ? '—' : `${r.ctr}%`}</td>
                    <td className="num">{r.position == null ? '—' : r.position}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {!loading && shown.length === 0 && (
            <div className="muted" style={{ padding: 32, textAlign: 'center', fontSize: 14 }}>
              {query ? `No queries match “${query}”. Add it as your own prompt instead.` : 'No queries yet.'}
            </div>
          )}
        </div>

        <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginTop: 20, padding: '14px 18px' }}>
          <div style={{ fontSize: 15 }}>
            <strong style={{ fontWeight: 600 }}>{count} selected</strong>
            <span className="muted">{'\u00a0'}of {rows.length.toLocaleString('en-US')} queries</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            <a href="/upload" style={{ fontSize: 14 }}>Back</a>
            <button className="btn" type="button" onClick={track} disabled={saving || count === 0}>
              {saving ? 'Saving…' : `Track ${count} prompt${count === 1 ? '' : 's'}`}
            </button>
          </div>
        </div>
        {error && <p className="err" role="alert" style={{ marginTop: 16 }}>{error}</p>}
        {saved != null && (
          <p role="status" style={{ marginTop: 16, fontSize: 15, color: '#1F7A44' }}>
            Saved {saved} tracked prompt{saved === 1 ? '' : 's'}.
          </p>
        )}
      </main>
    </div>
  )
}
