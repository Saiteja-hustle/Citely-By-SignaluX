'use client'
// Screen 4: upload Queries.csv, preview every row, then save them to keyword.
import { useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { supabaseBrowser } from '@/lib/supabase/client'
import { getMyReport, reportName } from '@/lib/report'
import { parseQueriesCsv, type QueryRow } from '@/lib/csv'
import { Steps } from '@/components/Steps'

type State =
  | { kind: 'empty' }
  | { kind: 'loading'; name: string }
  | { kind: 'error'; name: string; message: string }
  | { kind: 'preview'; name: string; rows: QueryRow[] }

const fmt = (n: number | null) => (n == null ? '—' : n.toLocaleString('en-US'))

export default function Upload() {
  const router = useRouter()
  const supabase = supabaseBrowser()
  const input = useRef<HTMLInputElement>(null)
  const [reportId, setReportId] = useState<number | null>(null)
  const [state, setState] = useState<State>({ kind: 'empty' })
  const [dragging, setDragging] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState('')

  useEffect(() => {
    getMyReport(supabase)
      .then((r) => (r ? setReportId(r.id) : router.replace('/brand')))
      .catch((e) => setSaveError(e.message))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  async function read(file: File) {
    setSaveError('')
    setState({ kind: 'loading', name: file.name })
    const result = parseQueriesCsv(await file.text(), file.name)
    if (result.rows) setState({ kind: 'preview', name: file.name, rows: result.rows })
    else setState({ kind: 'error', name: file.name, message: result.error })
  }

  function reset() {
    setState({ kind: 'empty' })
    if (input.current) input.current.value = ''
  }

  async function save() {
    if (state.kind !== 'preview' || reportId == null) return
    setSaving(true); setSaveError('')
    // New queries start untracked. A query already saved keeps its tracked flag; only its numbers update.
    const rows = state.rows.map((r) => ({ ...r, report_id: reportId, report_name: reportName(reportId) }))
    for (let i = 0; i < rows.length; i += 500) {
      const { error } = await supabase.from('keyword').upsert(rows.slice(i, i + 500), { onConflict: 'report_id,keyword' })
      if (error) { setSaving(false); return setSaveError(`Could not save: ${error.message}`) }
    }
    router.push('/pick')
  }

  return (
    <div style={{ minHeight: '100vh' }}>
      <Steps current={2} />
      <main style={{ maxWidth: 760, margin: '0 auto', padding: '48px 20px' }}>
        <h1 style={{ margin: '0 0 6px', fontSize: 26, fontWeight: 600 }}>Upload your Search Console report</h1>
        <p className="muted" style={{ margin: '0 0 28px', fontSize: 15, lineHeight: 1.5 }}>
          In Google Search Console, open Performance, then Export → Download CSV. Upload the <strong style={{ fontWeight: 600, color: '#15171C' }}>Queries.csv</strong> file from the zip.
        </p>

        <input ref={input} type="file" accept=".csv,text/csv" hidden
          onChange={(e) => { const f = e.target.files?.[0]; if (f) read(f) }} />

        {state.kind === 'empty' && (
          <div
            onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => { e.preventDefault(); setDragging(false); const f = e.dataTransfer.files?.[0]; if (f) read(f) }}
            style={{ border: `2px dashed ${dragging ? '#2B4FCB' : '#CDD2DA'}`, borderRadius: 12, background: '#fff', padding: '56px 24px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14, textAlign: 'center' }}>
            <svg width="40" height="40" viewBox="0 0 40 40" aria-hidden="true" fill="none" stroke="#2B4FCB" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 6h12l8 8v20H12z" /><path d="M24 6v8h8" /><path d="M22 30v-9M18 25l4-4 4 4" /></svg>
            <div style={{ fontSize: 16, fontWeight: 600 }}>Drop Queries.csv here</div>
            <div className="muted" style={{ fontSize: 14 }}>Needs columns: Top queries, Clicks, Impressions, CTR, Position</div>
            <button className="btn" type="button" onClick={() => input.current?.click()}>Choose file</button>
          </div>
        )}

        {state.kind === 'loading' && (
          <div role="status" className="card" style={{ padding: '56px 24px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14 }}>
            <span className="spin" />
            <div style={{ fontSize: 15, fontWeight: 500 }}>Reading {state.name}…</div>
            <div className="muted" style={{ fontSize: 14 }}>Checking columns and counting rows</div>
          </div>
        )}

        {state.kind === 'error' && (
          <div role="alert" style={{ border: '1px solid #F1C4BF', borderRadius: 12, background: '#FEF6F5', padding: 24, display: 'flex', gap: 14, alignItems: 'flex-start' }}>
            <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" style={{ flex: 'none', marginTop: 1 }}><circle cx="11" cy="11" r="9.5" fill="none" stroke="#B42318" strokeWidth="1.8" /><path d="M11 6.5v5.5M11 15.2v.3" stroke="#B42318" strokeWidth="1.8" strokeLinecap="round" /></svg>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, flex: 1 }}>
              <div style={{ fontSize: 16, fontWeight: 600, color: '#8A1C12' }}>We couldn&apos;t read {state.name}</div>
              <div style={{ fontSize: 14, lineHeight: 1.5 }}>{state.message}</div>
              <div style={{ marginTop: 8 }}><button className="btn btn2" type="button" onClick={reset}>Choose another file</button></div>
            </div>
          </div>
        )}

        {state.kind === 'preview' && (
          <div className="card" style={{ overflow: 'hidden' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12, padding: '16px 18px', borderBottom: '1px solid #E3E6EB' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="9" fill="#E7F4EC" /><path d="M6 10.3l2.6 2.6 5.4-5.6" stroke="#1F7A44" strokeWidth="1.8" fill="none" strokeLinecap="round" /></svg>
                <div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>{state.name}</div>
                  <div className="muted" style={{ fontSize: 13 }}>{state.rows.length.toLocaleString('en-US')} queries · all 5 columns found</div>
                </div>
              </div>
              <button className="lnk" type="button" onClick={reset}>Replace file</button>
            </div>
            <div style={{ maxHeight: 420, overflow: 'auto' }}>
              <table className="t" style={{ minWidth: 560 }}>
                <thead><tr>
                  <th scope="col" style={{ width: '44%' }}>Query</th>
                  <th scope="col" className="num">Clicks</th>
                  <th scope="col" className="num">Impressions</th>
                  <th scope="col" className="num">CTR</th>
                  <th scope="col" className="num">Position</th>
                </tr></thead>
                <tbody>
                  {state.rows.map((r) => (
                    <tr key={r.keyword}>
                      <td style={{ fontWeight: 500 }}>{r.keyword}</td>
                      <td className="num">{fmt(r.clicks)}</td>
                      <td className="num">{fmt(r.impressions)}</td>
                      <td className="num">{r.ctr == null ? '—' : `${r.ctr}%`}</td>
                      <td className="num">{r.position == null ? '—' : r.position}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {saveError && <p className="err" role="alert" style={{ marginTop: 16 }}>{saveError}</p>}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 24, gap: 12 }}>
          <a href="/brand" style={{ fontSize: 14 }}>Back</a>
          <button className="btn" type="button" onClick={save} disabled={state.kind !== 'preview' || saving || reportId == null}>
            {saving ? 'Saving…' : 'Continue'}
          </button>
        </div>
      </main>
    </div>
  )
}
