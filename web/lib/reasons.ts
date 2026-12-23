// Reads the Reasons tab: a pattern seen on each cited vendor page in the latest check.
// Only reads. db/phase3-ui.sql limits every read to your own report.
import type { SupabaseClient } from '@supabase/supabase-js'
import { competitorKey, utcDay, type Check, type Mention } from '@/lib/results'
// The one list of source types that get a reason, shared with worker.py.
import REASON_SOURCE_TYPES from '@/lib/reason-source-types.json'

const MAX = 5 // same top 5 as the Citations tab and the worker

type LatestMention = {
  id: number
  name: string
  source_url: string | null
  source_type: string | null
  found_by: 'ai' | 'list'
  has_citation: boolean | null
  is_search_keyword: boolean | null
}
type ReasoningRow = {
  id: number
  competitor_mention_id: number
  bucket: string | null
  verdict: string | null
  grounded: boolean | null
  cited_fact: string | null
  cited_chunk_id: string | null
  my_read: string | null
}
export type Status = 'passed' | 'idk' | 'unverified' | 'pending'
export type ReasonItem = {
  key: string
  name: string
  url: string | null
  bucket: string | null
  status: Status
  citedFact: string | null
  rubricId: string | null
  myRead: string | null
}

const eligible = (m: LatestMention) =>
  m.has_citation === true && m.is_search_keyword !== true &&
  (REASON_SOURCE_TYPES as string[]).includes(m.source_type ?? '')

// Passed: a real quote. I don't know: shown as it is, no fact.
// Couldn't verify: the quote check failed, so neither the fact nor the read is shown.
function toItem(key: string, m: LatestMention, r: ReasoningRow | undefined): ReasonItem {
  const base = { key, name: m.name, url: m.source_url, bucket: r?.bucket ?? null,
    citedFact: null, rubricId: null, myRead: null }
  if (!r) return { ...base, status: 'pending' }
  const verdict = r.verdict ?? ''
  if (!verdict.startsWith('PASS')) return { ...base, status: 'unverified' }
  const read = (r.my_read ?? '').trim()
  if (r.grounded !== true || read.toLowerCase().startsWith("i don't know")) {
    return { ...base, status: 'idk', myRead: read || "I don't know" }
  }
  const id = r.cited_chunk_id ?? ''
  return { ...base, status: 'passed', citedFact: r.cited_fact, myRead: read,
    rubricId: id.includes('::') ? id.split('::')[1] : null }
}

// allChecks/allMentions: what the Citations tab already loaded (newest check first).
export async function reasonsForLatest(
  supabase: SupabaseClient, latest: Check, allChecks: Check[], allMentions: Mention[],
): Promise<ReasonItem[]> {
  const { data: ms, error } = await supabase.from('competitor_mention')
    .select('id, name, source_url, source_type, found_by, has_citation, is_search_keyword')
    .eq('check_id', latest.id).order('id')
  if (error) throw error

  // one per competitor: found by 'ai' and 'list' = one, 'ai' first
  const picked = new Map<string, LatestMention>()
  for (const m of (ms ?? []) as LatestMention[]) {
    if (!eligible(m)) continue
    const k = competitorKey(m.name)
    const have = picked.get(k)
    if (!have || (have.found_by !== 'ai' && m.found_by === 'ai')) picked.set(k, m)
  }
  if (picked.size === 0) return []

  const ids = [...picked.values()].map((m) => m.id)
  const { data: rs, error: e2 } = await supabase.from('reasoning')
    .select('id, competitor_mention_id, bucket, verdict, grounded, cited_fact, cited_chunk_id, my_read')
    .in('competitor_mention_id', ids).order('id', { ascending: false })
  if (e2) throw e2
  const byMention = new Map<number, ReasoningRow>()
  for (const r of (rs ?? []) as ReasoningRow[]) {
    if (!byMention.has(r.competitor_mention_id)) byMention.set(r.competitor_mention_id, r) // newest
  }

  // same ranking as the Citations tab: days seen, then checks, then name
  const dayOf = new Map(allChecks.map((c) => [c.id, utcDay(c.checked_at)]))
  const days = new Map<string, Set<string>>()
  const checks = new Map<string, Set<number>>()
  for (const m of allMentions) {
    if (m.is_search_keyword === true || !dayOf.has(m.check_id)) continue
    const k = competitorKey(m.name)
    days.set(k, (days.get(k) ?? new Set()).add(dayOf.get(m.check_id)!))
    checks.set(k, (checks.get(k) ?? new Set()).add(m.check_id))
  }
  const ranked = [...picked.entries()].sort(([ka, a], [kb, b]) =>
    (days.get(kb)?.size ?? 0) - (days.get(ka)?.size ?? 0) ||
    (checks.get(kb)?.size ?? 0) - (checks.get(ka)?.size ?? 0) ||
    a.name.localeCompare(b.name))
  // competitors the worker explained come first, so a tie never hides one of them
  const done = ranked.filter(([, m]) => byMention.has(m.id))
  const rest = ranked.filter(([, m]) => !byMention.has(m.id))
  return [...done, ...rest].slice(0, MAX).map(([k, m]) => toItem(k, m, byMention.get(m.id)))
}
