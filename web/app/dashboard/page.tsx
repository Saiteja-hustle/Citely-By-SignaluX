'use client'
// Screen 6: Dashboard. One row per tracked prompt, from its newest check.
// "Check now" adds a run row (status queued). worker.py does the checking.
// This page re-reads the run every few seconds to show its live status.
import { useCallback, useEffect, useRef, useState } from 'react'
import { supabaseBrowser } from '@/lib/supabase/client'
import { getMyReport, type Report } from '@/lib/report'
import { Shell } from '@/components/Sidebar'
import {
  checksFor, competitorsOfCheck, errText, fmtWhen, latestByKeyword, latestRun, mentionsFor, trackedKeywords,
  type Check, type Keyword, type Run,
} from '@/lib/results'

type Row = { kw: Keyword; latest: Check | null; competitors: number | null }
type View = 'loading' | 'error' | 'empty' | 'ready'

const POLL_MS = 3000
const isOpen = (r: Run | null) => r?.status === 'queued' || r?.status === 'running'

export default function Dashboard() {
  const supabase = useRef(supabaseBrowser()).current
  const [view, setView] = useState<View>('loading')
  const [loadError, setLoadError] = useState('')
  const [report, setReport] = useState<Report | null>(null)
  const [rows, setRows] = useState<Row[]>([])
  const [run, setRun] = useState<Run | null>(null)
  const [progress, setProgress] = useState(0)
  const [watched, setWatched] = useState(false) // a run went from open to finished while this page was open
  const [note, setNote] = useState('')
  const [starting, setStarting] = useState(false)

  const loadResults = useCallback(async () => {
    const r = await getMyReport(supabase)
    if (!r) { window.location.href = '/brand'; return }
    setReport(r)
    const kws = await trackedKeywords(supabase, r.id)
    const checks = await checksFor(supabase, kws.map((k) => k.id))
    const latest = latestByKeyword(checks)
    const latestIds = [...latest.values()].map((c) => c.id)
    const mentions = await mentionsFor(supabase, latestIds)
    setRows(kws.map((kw) => {
      const c = latest.get(kw.id) ?? null
      return { kw, latest: c, competitors: c ? competitorsOfCheck(mentions, c.id).size : null }
    }))
    setRun(await latestRun(supabase, r.id))
    setView(kws.length ? 'ready' : 'empty')
  }, [supabase])

  const load = useCallback(() => {
    setView('loading'); setLoadError('')
    loadResults().catch((e) => { setLoadError(errText(e)); setView('error') })
  }, [loadResults])

  useEffect(() => { load() }, [load])

  // While a run is queued or running: re-read it, and count prompts checked so far.
  useEffect(() => {
    if (!report || !isOpen(run)) return
    const t = setInterval(async () => {
      try {
        const next = await latestRun(supabase, report.id)
        if (next?.status === 'running' && next.started_at) {
          const { data, error } = await supabase.from('checks').select('keyword_id')
            .in('keyword_id', rows.map((r) => r.kw.id)).gte('checked_at', next.started_at)
          if (error) throw error
          setProgress(new Set((data ?? []).map((d) => d.keyword_id)).size)
        }
        setRun(next)
        if (!isOpen(next)) { setWatched(true); setNote(''); await loadResults() }
      } catch { /* a missed poll is retried on the next tick */ }
    }, POLL_MS)
    return () => clearInterval(t)
  }, [report, run, rows, supabase, loadResults])

  async function checkNow() {
    if (!report || isOpen(run)) return
    setStarting(true); setNote(''); setWatched(false); setProgress(0)
    const { error } = await supabase.from('run').insert({ report_id: report.id })
    if (error?.code === '23505') setNote('A check is already running')
    else if (error) setNote(`Could not start the check: ${error.message}`)
    try { setRun(await latestRun(supabase, report.id)) } catch (e) { setNote(`Could not read the check status: ${errText(e)}`) }
    setStarting(false)
  }

  const n = rows.length
  const withAO = rows.filter((r) => r.latest?.overview_present).length
  const named = rows.filter((r) => r.latest?.named).length
  const busy = starting || isOpen(run)
  const brand = report?.brand_name ?? 'Your brand'

  let banner: { cls: string; text: string; spin?: boolean; retry?: boolean } | null = null
  if (run?.status === 'queued') banner = { cls: 'b-info', text: 'In queue. Your check starts in a moment.', spin: true }
  else if (run?.status === 'running') banner = { cls: 'b-info', text: `Checking Google for ${n} prompt${n === 1 ? '' : 's'}… ${progress} of ${n} done`, spin: true }
  else if (run?.status === 'failed') banner = { cls: 'b-bad', text: `Check failed: ${run.error ?? 'no reason given'}. Earlier results are still shown.`, retry: true }
  else if (run?.status === 'done' && watched) banner = { cls: 'b-ok', text: `Done. All ${n} prompt${n === 1 ? '' : 's'} checked.` }

  return (
    <Shell>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 16, marginBottom: 24 }}>
        <div>
          <h1 style={{ margin: '0 0 4px', fontSize: 24, fontWeight: 600 }}>Dashboard</h1>
          <p className="muted" style={{ margin: 0, fontSize: 14 }}>{brand} · Google AI Overviews, United States</p>
        </div>
        {view === 'ready' && (
          <button className="btn" type="button" onClick={checkNow} disabled={busy} style={{ height: 40, fontSize: 14 }}>
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M13.5 8a5.5 5.5 0 1 1-1.6-3.9M13.5 2.5v3h-3" /></svg>
            {run?.status === 'queued' ? 'Queued' : run?.status === 'running' ? 'Checking…' : starting ? 'Starting…' : 'Check now'}
          </button>
        )}
      </div>

      {view === 'ready' && note && <div role="status" className="banner b-info"><span style={{ flex: 1 }}>{note}</span></div>}
      {view === 'ready' && banner && (
        <div role="status" className={`banner ${banner.cls}`}>
          {banner.spin && <span className="spin16" aria-hidden="true" />}
          <span style={{ flex: 1 }}>{banner.text}</span>
          {banner.retry && <button type="button" onClick={checkNow} style={{ background: 'none', border: 0, font: 'inherit', fontWeight: 600, color: '#8A1C12', textDecoration: 'underline', cursor: 'pointer' }}>Try again</button>}
        </div>
      )}

      {view === 'loading' && (
        <div role="status" aria-label="Loading results" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 16 }}>
            <div className="sk" style={{ height: 96 }} /><div className="sk" style={{ height: 96 }} /><div className="sk" style={{ height: 96 }} />
          </div>
          <div className="sk" style={{ height: 230 }} />
        </div>
      )}

      {view === 'error' && (
        <div role="alert" style={{ background: '#FEF6F5', border: '1px solid #F1C4BF', borderRadius: 12, padding: '32px 24px', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
          <div style={{ fontSize: 18, fontWeight: 600, color: '#8A1C12' }}>We couldn&apos;t load your results</div>
          <div style={{ fontSize: 14 }}>Your prompts are safe. This is usually a short connection problem.</div>
          <div className="err">{loadError}</div>
          <button type="button" className="btn btn2" onClick={load} style={{ marginTop: 8, height: 40, fontSize: 14 }}>Retry</button>
        </div>
      )}

      {view === 'empty' && (
        <div className="card" style={{ padding: '64px 24px', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12 }}>
          <div style={{ fontSize: 18, fontWeight: 600 }}>No prompts tracked yet</div>
          <div className="muted" style={{ fontSize: 14, maxWidth: 380, lineHeight: 1.5 }}>Pick the searches you care about and we&apos;ll check whether AI Overviews name {brand}.</div>
          <a href="/pick" className="btn" style={{ marginTop: 8, height: 40, fontSize: 14 }}>Pick prompts</a>
        </div>
      )}

      {view === 'ready' && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 16, marginBottom: 24 }}>
            <Stat label="Prompts tracked" value={n} />
            <Stat label="With an AI Overview" value={withAO} of={`of ${n}`} />
            <Stat label={`${brand} named`} value={named} of={`of ${withAO} AI Overview${withAO === 1 ? '' : 's'}`} />
          </div>
          <div className="card" style={{ overflowX: 'auto' }}>
            <table className="t2" style={{ minWidth: 720 }}>
              <thead><tr>
                <th scope="col" style={{ width: '36%' }}>Prompt</th>
                <th scope="col" style={{ width: '16%' }}>AI Overview</th>
                <th scope="col" style={{ width: '16%' }}>Brand named</th>
                <th scope="col" className="num" style={{ width: '12%' }}>Competitors</th>
                <th scope="col" style={{ width: '20%' }}>Last checked</th>
              </tr></thead>
              <tbody>
                {rows.map(({ kw, latest, competitors }) => (
                  <tr key={kw.id}>
                    <th scope="row"><a href={`/prompt/${kw.id}`} style={{ color: '#15171C' }}>{kw.keyword}</a></th>
                    {!latest ? (
                      <>
                        <td className="muted">Not checked yet</td>
                        <td className="muted">—</td>
                        <td className="num muted">—</td>
                        <td className="muted">never</td>
                      </>
                    ) : (
                      <>
                        <td>{latest.overview_present ? <YesNo yes /> : <YesNo />}</td>
                        <td>{!latest.overview_present ? <span className="muted">No AI Overview</span> : latest.named ? <span className="named">Named</span> : <span className="notnamed">Not named</span>}</td>
                        <td className="num">{competitors}</td>
                        <td className="muted">{fmtWhen(latest.checked_at)}</td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Shell>
  )
}

function Stat({ label, value, of }: { label: string; value: number; of?: string }) {
  return (
    <div className="card" style={{ padding: '18px 20px' }}>
      <div className="muted" style={{ fontSize: 13 }}>{label}</div>
      <div style={{ fontSize: 30, fontWeight: 600, marginTop: 6 }}>
        {value}{of && <span className="muted" style={{ fontSize: 16, fontWeight: 500 }}> {of}</span>}
      </div>
    </div>
  )
}

function YesNo({ yes = false }: { yes?: boolean }) {
  return yes ? (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
      <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M2.5 7.3l2.8 2.8 6-6.3" stroke="#15171C" strokeWidth="1.8" fill="none" strokeLinecap="round" /></svg>Yes
    </span>
  ) : (
    <span className="muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
      <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 7h8" stroke="#555D6B" strokeWidth="1.8" strokeLinecap="round" /></svg>No
    </span>
  )
}
