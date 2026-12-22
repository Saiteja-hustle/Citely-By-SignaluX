'use client'
// Reasons tab on the prompt detail: a pattern seen on each cited vendor page in the latest check.
// It loads on its own, so a problem here never affects the Citations tab.
import { useCallback, useEffect, useState } from 'react'
import type { SupabaseClient } from '@supabase/supabase-js'
import { errText, type Check, type Mention } from '@/lib/results'
import { reasonsForLatest, type ReasonItem, type Status } from '@/lib/reasons'

const BUCKET: Record<string, string> = { article: 'Article' }
const STATUS: Record<Exclude<Status, 'pending'>, { text: string; style: React.CSSProperties }> = {
  passed: { text: 'Passed', style: { background: '#E7F4EC', borderColor: '#C6E6D2', color: '#1A6B3C' } },
  idk: { text: "I don't know", style: { background: '#F6F7F9', color: '#3A404B' } },
  unverified: { text: "Couldn't verify", style: { background: '#FDF1E6', borderColor: '#F2D3B3', color: '#93400B' } },
}

export function Reasons({ supabase, latest, checks, mentions }: {
  supabase: SupabaseClient; latest: Check; checks: Check[]; mentions: Mention[]
}) {
  const [items, setItems] = useState<ReasonItem[] | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setItems(null); setError('')
    try {
      setItems(await reasonsForLatest(supabase, latest, checks, mentions))
    } catch (e) {
      setError(errText(e))
    }
  }, [supabase, latest, checks, mentions])

  useEffect(() => { load() }, [load])

  return (
    <div role="tabpanel">
      <h2 style={{ margin: '0 0 10px', fontSize: 16, fontWeight: 600 }}>Pattern seen on cited pages</h2>

      {!items && !error && (
        <div role="status" aria-label="Loading reasons" className="sk" style={{ height: 160 }} />
      )}

      {error && (
        <div role="alert" style={{ background: '#FEF6F5', border: '1px solid #F1C4BF', borderRadius: 12, padding: '24px', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
          <div style={{ fontSize: 16, fontWeight: 600, color: '#8A1C12' }}>We couldn&apos;t load this tab</div>
          <div className="err">{error}</div>
          <button type="button" className="btn btn2" onClick={load} style={{ marginTop: 8, height: 40, fontSize: 14 }}>Retry</button>
        </div>
      )}

      {items && items.length === 0 && (
        <div className="card"><p className="muted" style={{ padding: 24, margin: 0, fontSize: 14 }}>No vendor pages cited for this prompt.</p></div>
      )}

      {items && items.length > 0 && items.every((i) => i.status === 'pending') && (
        <div className="card"><p className="muted" style={{ padding: 24, margin: 0, fontSize: 14 }}>Not analysed yet</p></div>
      )}

      {items && items.some((i) => i.status !== 'pending') && (
        <div className="card">
          {items.map((it, n) => (
            <div key={it.key} style={{ padding: '16px 20px', borderTop: n ? '1px solid #EEF0F3' : 0 }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
                {it.url
                  ? <a href={it.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 15, fontWeight: 600 }}>{it.name}</a>
                  : <span style={{ fontSize: 15, fontWeight: 600 }}>{it.name}</span>}
                {it.bucket && <span className="tag">{BUCKET[it.bucket] ?? it.bucket}</span>}
                {it.status === 'pending'
                  ? <span className="muted" style={{ fontSize: 13 }}>Not analysed yet</span>
                  : <span className="tag" style={STATUS[it.status].style}>{STATUS[it.status].text}</span>}
              </div>
              {it.status === 'passed' && (
                <div style={{ marginTop: 10, fontSize: 14 }}>
                  <div className="muted" style={{ fontSize: 13, fontWeight: 500 }}>Cited fact</div>
                  <div style={{ marginTop: 2 }}>&ldquo;{it.citedFact}&rdquo;</div>
                  {it.rubricId && <div style={{ marginTop: 2, fontSize: 11, color: '#8A919E' }}>{it.rubricId}</div>}
                </div>
              )}
              {(it.status === 'passed' || it.status === 'idk') && (
                <div style={{ marginTop: 10, fontSize: 14 }}>
                  <div className="muted" style={{ fontSize: 13, fontWeight: 500 }}>My read</div>
                  <div style={{ marginTop: 2, whiteSpace: 'pre-line' }}>{it.myRead}</div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
