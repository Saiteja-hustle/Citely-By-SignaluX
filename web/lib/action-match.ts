// Rules for the Actions tab and the competitor action items. No imports, so
// web/lib/action-match.test.ts can run them offline with `node --test`.

export type TopPickRow = {
  rank: number
  priority: string | null
  task: string | null
  where_to_fix: string | null
  why: string | null
  run_date: string
}
export type ActionRow = {
  id: number
  run_date: string
  status: string
  priority: string | null
  task: string | null
  where_to_fix: string | null
  why: string | null
  scope: string | null
  competitors: string | null
  source_urls: string | null
}

// A row with no task, or a task that starts with "no action", is hidden.
export const isNoAction = (task: string | null) => {
  const t = (task ?? '').trim().toLowerCase()
  return t === '' || t.startsWith('no action')
}

const latestDate = (rows: { run_date: string }[]) =>
  rows.reduce((m, r) => (r.run_date > m ? r.run_date : m), '')

export type TopPickView =
  | { state: 'none' }
  | { state: 'no-action'; runDate: string }
  | { state: 'rows'; runDate: string; rows: TopPickRow[] }

// Keyword Top 5 of the latest run date, in rank order, "no action" rows hidden.
export function topPickView(rows: TopPickRow[]): TopPickView {
  if (rows.length === 0) return { state: 'none' }
  const runDate = latestDate(rows)
  const shown = rows.filter((r) => r.run_date === runDate && !isNoAction(r.task))
    .sort((a, b) => a.rank - b.rank)
  return shown.length ? { state: 'rows', runDate, rows: shown } : { state: 'no-action', runDate }
}

// Same comparison as competitorKey in lib/results.ts.
const key = (name: string) => name.trim().toLowerCase()
export const splitList = (text: string | null) =>
  (text ?? '').split(/[,\n]/).map((s) => s.trim()).filter(Boolean)

const PRIORITY_ORDER: Record<string, number> = { P1: 0, P2: 1, P3: 2 }

// The clicked competitor's own items: status 'action', scope exactly "this page only",
// latest action run date of this keyword, the name is one of the row's competitors,
// and, when both sides have links, one of the competitor's cited links is in the row.
// Anything that does not match is left out: nothing is better than the wrong items.
export function itemsForCompetitor(rows: ActionRow[], name: string, urls: string[]): ActionRow[] {
  if (rows.length === 0) return []
  const runDate = latestDate(rows)
  const want = key(name)
  const mine = new Set(urls.map((u) => u.trim()).filter(Boolean))
  return rows.filter((r) => {
    if (r.run_date !== runDate || r.status !== 'action' || isNoAction(r.task)) return false
    if ((r.scope ?? '').trim().toLowerCase() !== 'this page only') return false
    if (!splitList(r.competitors).some((c) => key(c) === want)) return false
    const theirs = splitList(r.source_urls)
    if (theirs.length && mine.size && !theirs.some((u) => mine.has(u))) return false
    return true
  }).sort((a, b) => (PRIORITY_ORDER[a.priority ?? ''] ?? 9) - (PRIORITY_ORDER[b.priority ?? ''] ?? 9) || a.id - b.id)
}

// '2026-12-18' -> 'Dec 18, 2026'
export function fmtRunDate(d: string) {
  const t = new Date(`${d}T00:00:00Z`)
  return Number.isNaN(t.getTime()) ? d
    : t.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
}
