'use client'
// Screen 7: Prompt detail. Citations tab, the Reasons tab (components/Reasons.tsx)
// and the Actions tab (components/Actions.tsx). A competitor name opens its own action items.
// Top 5 competitors: each counted once per check (found by 'ai' and 'list' = one),
// ranked by the number of days they appeared. Results by date: one row per check.
import { Fragment, useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'next/navigation'
import { supabaseBrowser } from '@/lib/supabase/client'
import { getMyReport, type Report } from '@/lib/report'
import { Shell } from '@/components/Sidebar'
import { Reasons } from '@/components/Reasons'
import { Actions, CompetitorItems } from '@/components/Actions'
import {
  checksFor, competitorKey, competitorsOfCheck, errText, fmtWhen, mentionsFor, SOURCE_TYPE,
  utcDay, type Check, type Keyword, type Mention,
} from '@/lib/results'

type Top = { key: string; name: string; days: number; checks: number; source: Mention | null; inList: boolean; urls: string[] }
type ByDate = { check: Check; names: string[] }
type Data = { kw: Keyword; report: Report; checks: Check[]; mentions: Mention[]; top: Top[]; checkedDays: number; byDate: ByDate[] }

function build(kw: Keyword, report: Report, checks: Check[], mentions: Mention[]): Data {
  // checks arrive newest first
  const list = new Set((report.competitors ?? []).map(competitorKey))
  const tops = new Map<string, Top & { daySet: Set<string> }>()
  const byDate: ByDate[] = []
  for (const c of checks) {
    const comps = competitorsOfCheck(mentions, c.id)
    byDate.push({ check: c, names: [...comps.values()].map((ms) => ms[0].name) })
    for (const [key, ms] of comps) {
      let t = tops.get(key)
      if (!t) {
        t = { key, name: ms[0].name, days: 0, checks: 0, source: null, inList: list.has(key), urls: [], daySet: new Set() }
        tops.set(key, t)
      }
      t.checks += 1
      for (const m of ms) if (m.source_url && !t.urls.includes(m.source_url)) t.urls.push(m.source_url)
      t.daySet.add(utcDay(c.checked_at))
      // newest mention with a link; 'ai' first, it carries the cited source
      if (!t.source?.source_url) {
        const withUrl = ms.filter((m) => m.source_url).sort((a, b) => (a.found_by === 'ai' ? -1 : 1) - (b.found_by === 'ai' ? -1 : 1))[0]
        t.source = withUrl ?? t.source ?? ms[0]
      }
    }
  }
  const top = [...tops.values()]
    .map(({ daySet, ...t }) => ({ ...t, days: daySet.size }))
    .sort((a, b) => b.days - a.days || b.checks - a.checks || a.name.localeCompare(b.name))
    .slice(0, 5)
  const checkedDays = new Set(checks.map((c) => utcDay(c.checked_at))).size
  return { kw, report, checks, mentions, top, checkedDays, byDate }
}

export default function PromptDetail() {
  const { id } = useParams<{ id: string }>()
  const supabase = useRef(supabaseBrowser()).current
  const [data, setData] = useState<Data | null>(null)
  const [missing, setMissing] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState<'citations' | 'reasons' | 'actions'>('citations')
  const [openKey, setOpenKey] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true); setError(''); setMissing(false)
    try {
      const report = await getMyReport(supabase)
      if (!report) { window.location.href = '/brand'; return }
      const { data: kw, error } = await supabase.from('keyword')
        .select('id, keyword, impressions, clicks, position')
        .eq('id', Number(id)).eq('report_id', report.id).maybeSingle()
      if (error) throw error
      if (!kw) { setMissing(true); return }
      const checks = await checksFor(supabase, [kw.id])
      const mentions = await mentionsFor(supabase, checks.map((c) => c.id))
      setData(build(kw, report, checks, mentions))
    } catch (e) {
      setError(errText(e))
    } finally {
      setLoading(false)
    }
  }, [id, supabase])

  useEffect(() => { load() }, [load])

  const latest = data?.checks[0] ?? null
  const brand = data?.report.brand_name ?? 'Your brand'
  const facts = data ? [
    data.kw.position != null && `Position ${data.kw.position}`,
    data.kw.impressions != null && `${data.kw.impressions.toLocaleString('en-US')} impressions`,
    data.kw.clicks != null && `${data.kw.clicks.toLocaleString('en-US')} clicks`,
  ].filter(Boolean).join(' · ') : ''

  return (
    <Shell>
      <a href="/dashboard" style={{ fontSize: 14 }}>← Dashboard</a>

      {loading && (
        <div role="status" aria-label="Loading prompt" style={{ display: 'flex', flexDirection: 'column', gap: 16, marginTop: 16 }}>
          <div className="sk" style={{ height: 40, maxWidth: 420 }} />
          <div className="sk" style={{ height: 200 }} />
        </div>
      )}

      {!loading && error && (
        <div role="alert" style={{ marginTop: 16, background: '#FEF6F5', border: '1px solid #F1C4BF', borderRadius: 12, padding: '32px 24px', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
          <div style={{ fontSize: 18, fontWeight: 600, color: '#8A1C12' }}>We couldn&apos;t load this prompt</div>
          <div className="err">{error}</div>
          <button type="button" className="btn btn2" onClick={load} style={{ marginTop: 8, height: 40, fontSize: 14 }}>Retry</button>
        </div>
      )}

      {!loading && missing && (
        <div className="card" style={{ marginTop: 16, padding: '48px 24px', textAlign: 'center' }}>
          <div style={{ fontSize: 18, fontWeight: 600 }}>Prompt not found</div>
          <p className="muted" style={{ fontSize: 14 }}>It is not one of your prompts. Go back to the dashboard.</p>
        </div>
      )}

      {!loading && data && (
        <>
          <h1 style={{ margin: '10px 0 12px', fontSize: 24, fontWeight: 600 }}>{data.kw.keyword}</h1>
          <div className="muted" style={{ display: 'flex', flexWrap: 'wrap', gap: '8px 20px', fontSize: 14, marginBottom: 20 }}>
            {latest ? (
              <>
                <span>AI Overview: <strong style={{ color: '#15171C', fontWeight: 600 }}>{latest.overview_present ? 'Yes' : 'No'}</strong></span>
                {latest.overview_present && (
                  <span>{brand}: <strong style={{ color: latest.named ? '#1A6B3C' : '#93400B', fontWeight: 600 }}>{latest.named ? 'Named' : 'Not named'}</strong></span>
                )}
              </>
            ) : <span>Not checked yet</span>}
            {facts && <span>{facts}</span>}
            <span>Last checked {latest ? fmtWhen(latest.checked_at) : 'never'}</span>
          </div>

          <div role="tablist" aria-label="Prompt detail" style={{ display: 'flex', borderBottom: '1px solid #E3E6EB', marginBottom: 24 }}>
            {(['citations', 'reasons', 'actions'] as const).map((t) => (
              <button key={t} role="tab" type="button" aria-selected={tab === t} onClick={() => setTab(t)}
                style={{ height: 44, padding: '0 4px', marginRight: 24, background: 'none', border: 0, borderBottom: tab === t ? '2px solid #2B4FCB' : '2px solid transparent', font: 'inherit', fontSize: 15, fontWeight: tab === t ? 600 : 500, color: tab === t ? '#1E3A9E' : '#555D6B', cursor: 'pointer' }}>
                {t === 'citations' ? 'Citations' : t === 'reasons' ? 'Reasons' : 'Actions'}
              </button>
            ))}
          </div>

          {tab === 'actions' ? (
            <Actions supabase={supabase} keywordId={data.kw.id} />
          ) : data.checks.length === 0 ? (
            <div className="card" style={{ padding: '48px 24px', textAlign: 'center' }}>
              <div style={{ fontSize: 18, fontWeight: 600 }}>Not checked yet</div>
              <p className="muted" style={{ fontSize: 14 }}>Use Check now on the dashboard. Results show here when the check is done.</p>
            </div>
          ) : tab === 'reasons' && latest ? (
            <Reasons supabase={supabase} latest={latest} checks={data.checks} mentions={data.mentions} />
          ) : (
            <div role="tabpanel">
              <h2 style={{ margin: '0 0 10px', fontSize: 16, fontWeight: 600 }}>Top 5 competitors cited</h2>
              <div className="card" style={{ overflowX: 'auto', marginBottom: 32 }}>
                {data.top.length === 0 ? (
                  <p className="muted" style={{ padding: 24, margin: 0, fontSize: 14 }}>No competitors named in any check yet.</p>
                ) : (
                  <table className="t2" style={{ minWidth: 620 }}>
                    <thead><tr>
                      <th scope="col" style={{ width: '24%' }}>Competitor</th>
                      <th scope="col" style={{ width: '18%' }}>Source type</th>
                      <th scope="col" style={{ width: '40%' }}>Cited page</th>
                      <th scope="col" className="num" style={{ width: '18%' }}>Days seen (of {data.checkedDays})</th>
                    </tr></thead>
                    <tbody>
                      {data.top.map((t) => {
                        const type = t.source?.source_type ?? 'unknown'
                        const url = t.source?.source_url
                        return (
                          <Fragment key={t.key}>
                          <tr>
                            <th scope="row">
                              <button type="button" aria-expanded={openKey === t.key} onClick={() => setOpenKey(openKey === t.key ? null : t.key)}
                                style={{ background: 'none', border: 0, padding: 0, font: 'inherit', fontWeight: 'inherit', color: '#2B4FCB', textDecoration: 'underline', cursor: 'pointer', textAlign: 'left' }}>
                                {t.name}
                              </button>{!t.inList && <span className="muted" style={{ fontSize: 12, fontWeight: 400 }}> · not in your list</span>}</th>
                            <td><span className="tag" style={type === 'unknown' ? { borderStyle: 'dashed', color: '#555D6B' } : undefined}>{SOURCE_TYPE[type] ?? type}</span></td>
                            <td style={{ wordBreak: 'break-all' }}>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{url.replace(/^https?:\/\/(www\.)?/, '')}</a> : <span className="muted">No link found</span>}</td>
                            <td className="num">{t.days}</td>
                          </tr>
                          {openKey === t.key && (
                            <tr><td colSpan={4} style={{ background: '#F8F9FB' }}>
                              <CompetitorItems supabase={supabase} keywordId={data.kw.id} name={t.name} urls={t.urls} />
                            </td></tr>
                          )}
                          </Fragment>
                        )
                      })}
                    </tbody>
                  </table>
                )}
              </div>

              <h2 style={{ margin: '0 0 10px', fontSize: 16, fontWeight: 600 }}>Results by date</h2>
              <div className="card" style={{ overflowX: 'auto' }}>
                <table className="t2" style={{ minWidth: 620 }}>
                  <thead><tr>
                    <th scope="col" style={{ width: '24%' }}>Date</th>
                    <th scope="col" style={{ width: '14%' }}>AI Overview</th>
                    <th scope="col" style={{ width: '18%' }}>{brand}</th>
                    <th scope="col" style={{ width: '44%' }}>Named instead</th>
                  </tr></thead>
                  <tbody>
                    {data.byDate.map(({ check, names }) => (
                      <tr key={check.id}>
                        <th scope="row">{fmtWhen(check.checked_at)}</th>
                        {check.overview_present ? (
                          <>
                            <td>Yes</td>
                            <td style={{ color: check.named ? '#1A6B3C' : '#93400B' }}>{check.named ? 'Named' : 'Not named'}</td>
                            <td>{names.length ? names.join(', ') : <span className="muted">None</span>}</td>
                          </>
                        ) : (
                          <><td className="muted">No</td><td className="muted">—</td><td className="muted">—</td></>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </Shell>
  )
}
