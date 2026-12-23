'use client'
// Actions tab on the prompt detail: the keyword Top 5 of the latest run (keyword_top_pick).
// CompetitorItems: one competitor's own action items, opened from the Citations tab.
// Each loads on its own, so a problem here never affects the Citations or Reasons tab.
import { useCallback, useEffect, useState } from 'react'
import type { SupabaseClient } from '@supabase/supabase-js'
import { errText } from '@/lib/results'
import { actionItemsFor, topPickFor } from '@/lib/actions'
import { fmtRunDate, itemsForCompetitor, topPickView, type ActionRow, type TopPickView } from '@/lib/action-match'

const Priority = ({ p }: { p: string | null }) => (p ? <span className="tag">{p}</span> : null)

function LoadError({ error, retry }: { error: string; retry: () => void }) {
  return (
    <div role="alert" style={{ background: '#FEF6F5', border: '1px solid #F1C4BF', borderRadius: 12, padding: '24px', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
      <div style={{ fontSize: 16, fontWeight: 600, color: '#8A1C12' }}>We couldn&apos;t load this</div>
      <div className="err">{error}</div>
      <button type="button" className="btn btn2" onClick={retry} style={{ marginTop: 8, height: 40, fontSize: 14 }}>Retry</button>
    </div>
  )
}

export function Actions({ supabase, keywordId }: { supabase: SupabaseClient; keywordId: number }) {
  const [view, setView] = useState<TopPickView | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setView(null); setError('')
    try {
      setView(topPickView(await topPickFor(supabase, keywordId)))
    } catch (e) {
      setError(errText(e))
    }
  }, [supabase, keywordId])

  useEffect(() => { load() }, [load])

  return (
    <div role="tabpanel">
      <h2 style={{ margin: '0 0 4px', fontSize: 16, fontWeight: 600 }}>Top 5 actions</h2>
      {view && view.state !== 'none' && (
        <div className="muted" style={{ fontSize: 13, marginBottom: 10 }}>From the {fmtRunDate(view.runDate)} run</div>
      )}

      {!view && !error && <div role="status" aria-label="Loading actions" className="sk" style={{ height: 160, marginTop: 10 }} />}
      {error && <LoadError error={error} retry={load} />}

      {view?.state === 'none' && (
        <div className="card" style={{ marginTop: 10 }}><p className="muted" style={{ padding: 24, margin: 0, fontSize: 14 }}>Not generated yet</p></div>
      )}
      {view?.state === 'no-action' && (
        <div className="card"><p className="muted" style={{ padding: 24, margin: 0, fontSize: 14 }}>No action needed for this prompt.</p></div>
      )}
      {view?.state === 'rows' && (
        <div className="card" style={{ overflowX: 'auto' }}>
          <table className="t2" style={{ minWidth: 720 }}>
            <thead><tr>
              <th scope="col" className="num" style={{ width: '5%' }}>#</th>
              <th scope="col" style={{ width: '9%' }}>Priority</th>
              <th scope="col" style={{ width: '30%' }}>Task</th>
              <th scope="col" style={{ width: '18%' }}>Where</th>
              <th scope="col" style={{ width: '38%' }}>Why</th>
            </tr></thead>
            <tbody>
              {view.rows.map((r) => (
                <tr key={r.rank} style={{ verticalAlign: 'top' }}>
                  <td className="num">{r.rank}</td>
                  <td><Priority p={r.priority} /></td>
                  <th scope="row" style={{ fontWeight: 500 }}>{r.task}</th>
                  <td style={{ wordBreak: 'break-word' }}>{r.where_to_fix}</td>
                  <td style={{ whiteSpace: 'pre-line' }}>{r.why}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

// urls: every cited link this competitor has in the loaded checks (used only to match rows).
export function CompetitorItems({ supabase, keywordId, name, urls }: {
  supabase: SupabaseClient; keywordId: number; name: string; urls: string[]
}) {
  const [items, setItems] = useState<ActionRow[] | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setItems(null); setError('')
    try {
      setItems(itemsForCompetitor(await actionItemsFor(supabase, keywordId), name, urls))
    } catch (e) {
      setError(errText(e))
    }
  }, [supabase, keywordId, name, urls])

  useEffect(() => { load() }, [load])

  return (
    <div style={{ padding: '4px 0 8px' }}>
      <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 8 }}>Action items for {name}</div>
      {!items && !error && <div role="status" aria-label="Loading action items" className="sk" style={{ height: 60 }} />}
      {error && <LoadError error={error} retry={load} />}
      {items && items.length === 0 && (
        <p className="muted" style={{ margin: 0, fontSize: 14 }}>No action items for this page alone. Shared items are in the Actions tab.</p>
      )}
      {items && items.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {items.map((it) => (
            <div key={it.id} style={{ fontSize: 14 }}>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
                <Priority p={it.priority} />
                <span style={{ fontWeight: 500 }}>{it.task}</span>
              </div>
              {it.where_to_fix && <div style={{ marginTop: 4 }}><span className="muted">Where: </span>{it.where_to_fix}</div>}
              {it.why && <div style={{ marginTop: 4, whiteSpace: 'pre-line' }}><span className="muted">Why: </span>{it.why}</div>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
