// Reads Queries.csv from a Google Search Console export.
// Google names the first column "Top queries"; "query" is also accepted.

export type QueryRow = {
  keyword: string
  clicks: number | null
  impressions: number | null
  ctr: number | null // as written in the file: "14.8%" -> 14.8
  position: number | null
}

export type ParseResult = { rows: QueryRow[]; error: null } | { rows: null; error: string }

// Splits CSV text into rows of cells. Handles quoted cells with commas.
function splitCsv(text: string): string[][] {
  const out: string[][] = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  for (let i = 0; i < text.length; i++) {
    const ch = text[i]
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++ }
      else if (ch === '"') quoted = false
      else cell += ch
    } else if (ch === '"') quoted = true
    else if (ch === ',') { row.push(cell); cell = '' }
    else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++
      row.push(cell); out.push(row); row = []; cell = ''
    } else cell += ch
  }
  if (cell !== '' || row.length) { row.push(cell); out.push(row) }
  return out.filter((r) => r.some((c) => c.trim() !== ''))
}

function num(v: string | undefined): number | null {
  if (v == null) return null
  const n = parseFloat(v.replace(/[%,\s]/g, ''))
  return Number.isFinite(n) ? n : null
}

export function parseQueriesCsv(text: string, fileName: string): ParseResult {
  const lines = splitCsv(text.replace(/^\uFEFF/, ''))
  if (lines.length === 0) return { rows: null, error: `${fileName} is empty.` }

  const head = lines[0].map((h) => h.trim().toLowerCase())
  const find = (...names: string[]) => head.findIndex((h) => names.includes(h))
  const col = {
    query: find('top queries', 'query', 'queries'),
    clicks: find('clicks'),
    impressions: find('impressions'),
    ctr: find('ctr'),
    position: find('position'),
  }

  if (col.query < 0) {
    return {
      rows: null,
      error: `This file has no query column. It may be a different export. Upload Queries.csv from the same zip instead.`,
    }
  }
  const missing = (['clicks', 'impressions', 'ctr', 'position'] as const).filter((k) => col[k] < 0)
  if (missing.length) {
    return { rows: null, error: `This file is missing these columns: ${missing.join(', ')}.` }
  }

  const seen = new Set<string>()
  const rows: QueryRow[] = []
  for (const line of lines.slice(1)) {
    const keyword = (line[col.query] ?? '').trim()
    if (!keyword || seen.has(keyword)) continue
    seen.add(keyword)
    rows.push({
      keyword,
      clicks: num(line[col.clicks]),
      impressions: num(line[col.impressions]),
      ctr: num(line[col.ctr]),
      position: num(line[col.position]),
    })
  }
  if (rows.length === 0) return { rows: null, error: `${fileName} has a header but no queries.` }
  return { rows, error: null }
}
