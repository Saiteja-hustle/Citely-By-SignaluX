// Reads results for the dashboard and prompt detail.
// Only reads. The access rules in db/phase2-ui.sql limit every read to your own report.
import type { SupabaseClient } from '@supabase/supabase-js'

export type Keyword = {
  id: number
  keyword: string
  impressions: number | null
  clicks: number | null
  position: number | null
}
export type Check = {
  id: number
  keyword_id: number
  checked_at: string
  overview_present: boolean
  named: boolean
}
export type Mention = {
  check_id: number
  name: string
  source_url: string | null
  source_type: string | null
  found_by: 'ai' | 'list'
  is_search_keyword: boolean | null
}
export type Run = {
  id: number
  status: 'queued' | 'running' | 'done' | 'failed'
  requested_at: string
  started_at: string | null
  finished_at: string | null
  error: string | null
}

const PAGE = 1000

// Reads every row, 1000 at a time (Supabase returns at most 1000 per request).
async function all<T>(build: (from: number, to: number) => PromiseLike<{ data: T[] | null; error: unknown }>): Promise<T[]> {
  const rows: T[] = []
  for (;;) {
    const { data, error } = await build(rows.length, rows.length + PAGE - 1)
    if (error) throw error
    rows.push(...(data ?? []))
    if (!data || data.length < PAGE) return rows
  }
}

const CHUNK = 200 // ids per request, so the address stays short

export async function trackedKeywords(supabase: SupabaseClient, reportId: number) {
  return all<Keyword>((a, b) =>
    supabase.from('keyword').select('id, keyword, impressions, clicks, position')
      .eq('report_id', reportId).eq('tracked', true).order('id').range(a, b))
}

// Checks of these keywords, newest first. raw_response is left out: it is large.
export async function checksFor(supabase: SupabaseClient, keywordIds: number[]) {
  const out: Check[] = []
  for (let i = 0; i < keywordIds.length; i += CHUNK) {
    const ids = keywordIds.slice(i, i + CHUNK)
    out.push(...await all<Check>((a, b) =>
      supabase.from('checks').select('id, keyword_id, checked_at, overview_present, named')
        .in('keyword_id', ids).order('checked_at', { ascending: false }).order('id', { ascending: false }).range(a, b)))
  }
  return out
}

export async function mentionsFor(supabase: SupabaseClient, checkIds: number[]) {
  const out: Mention[] = []
  for (let i = 0; i < checkIds.length; i += CHUNK) {
    const ids = checkIds.slice(i, i + CHUNK)
    out.push(...await all<Mention>((a, b) =>
      supabase.from('competitor_mention').select('check_id, name, source_url, source_type, found_by, is_search_keyword')
        .in('check_id', ids).order('id').range(a, b)))
  }
  return out
}

export async function latestRun(supabase: SupabaseClient, reportId: number): Promise<Run | null> {
  const { data, error } = await supabase.from('run')
    .select('id, status, requested_at, started_at, finished_at, error')
    .eq('report_id', reportId).order('requested_at', { ascending: false }).order('id', { ascending: false })
    .limit(1).maybeSingle()
  if (error) throw error
  return data
}

// The newest check of each keyword.
export function latestByKeyword(checks: Check[]): Map<number, Check> {
  const m = new Map<number, Check>()
  for (const c of checks) {
    const have = m.get(c.keyword_id)
    if (!have || c.checked_at > have.checked_at || (c.checked_at === have.checked_at && c.id > have.id)) m.set(c.keyword_id, c)
  }
  return m
}

// A mention counts as a competitor unless it is just the searched word itself.
// One competitor is counted once per check, even when found by both 'ai' and 'list'.
export const competitorKey = (name: string) => name.trim().toLowerCase()
export function competitorsOfCheck(mentions: Mention[], checkId: number): Map<string, Mention[]> {
  const m = new Map<string, Mention[]>()
  for (const x of mentions) {
    if (x.check_id !== checkId || x.is_search_keyword === true) continue
    const k = competitorKey(x.name)
    m.set(k, [...(m.get(k) ?? []), x])
  }
  return m
}

export const SOURCE_TYPE: Record<string, string> = {
  vendor_blog: 'Vendor blog',
  third_party_roundup: 'Third-party roundup',
  discussion_thread: 'Discussion thread',
  youtube_video: 'YouTube video',
  unknown: 'Unknown',
}

// All dates and times are shown in UTC, so they match the database exactly.
export function fmtWhen(iso: string) {
  return new Date(iso).toLocaleString('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' }) + ' UTC'
}
export const utcDay = (iso: string) => new Date(iso).toISOString().slice(0, 10)
export function fmtDay(day: string) {
  return new Date(day + 'T00:00:00Z').toLocaleDateString('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric' })
}

export const errText = (e: unknown) =>
  e instanceof Error ? e.message : typeof e === 'object' && e && 'message' in e ? String((e as { message: unknown }).message) : String(e)
