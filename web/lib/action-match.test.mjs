// Offline test for the Actions tab rules. No network, no Supabase, no packages.
// Run from web/:  node --test lib/action-match.test.mjs
// Rows are shaped like the Dec 18 "18th Dec - Round 3" sheet.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { fmtRunDate, isNoAction, itemsForCompetitor, splitList, topPickView } from './action-match.ts'

const D = '2026-12-18'
const top = (rank, priority, task, run_date = D) => ({ rank, priority, task, where_to_fix: 'page targeting: x', why: 'w', run_date })

test('Top 5 "loom cheaper alternative": 5 rows in rank order, priority as stored', () => {
  const rows = [
    top(4, 'P3', 'Use a plain-language title that names the free Loom alternative'),
    top(1, 'P1', 'Open each H2 section with a direct one- or two-sentence answer'),
    top(5, 'P3', 'Add FAQPage and SoftwareApplication schema markup'),
    top(2, 'P2', "Retitle the page as a direct answer to 'loom cheaper alternative'"),
    top(3, 'P3', 'Write H2 answers of 40 words or fewer'),
  ]
  const v = topPickView(rows)
  assert.equal(v.state, 'rows')
  assert.equal(v.runDate, D)
  assert.deepEqual(v.rows.map((r) => r.rank), [1, 2, 3, 4, 5])
  assert.deepEqual(v.rows.map((r) => r.priority), ['P1', 'P2', 'P3', 'P3', 'P3'])
})

test('Top 5 "video bitrate calculator": fewer than 5 rows is fine', () => {
  const v = topPickView([top(2, 'P3', 'Add a named author'), top(1, 'P3', 'Show a visible last-updated date')])
  assert.deepEqual(v.rows.map((r) => r.rank), [1, 2])
})

test('Top 5 empty states', () => {
  assert.deepEqual(topPickView([]), { state: 'none' })
  const v = topPickView([top(1, null, 'no action: no gap'), top(2, null, ''), top(3, null, null)])
  assert.deepEqual(v, { state: 'no-action', runDate: D })
})

test('Top 5: "no action" rows hidden, priority never invented, only the latest run date', () => {
  const v = topPickView([top(1, null, 'Do X'), top(2, 'P2', 'No action: thin page'), top(1, 'P1', 'Old', '2026-12-10')])
  assert.equal(v.rows.length, 1)
  assert.equal(v.rows[0].task, 'Do X')
  assert.equal(v.rows[0].priority, null)
})

test('isNoAction and splitList', () => {
  assert.ok(isNoAction('  No action: model wrote no item'))
  assert.ok(!isNoAction('Add a table'))
  assert.deepEqual(splitList('Cap, Descript,\nLoom ,, '), ['Cap', 'Descript', 'Loom'])
  assert.deepEqual(splitList(null), [])
})

// "tella alternative": one puppydog.io page backs 6 competitors.
const PUPPY = 'https://www.puppydog.io/blog/tella-alternatives'
const FVC = 'https://www.free-videoconverter.net/screen-recording/tella-alternatives/'
let n = 0
const item = (o) => ({ id: ++n, run_date: D, status: 'action', priority: 'P3', task: 'Task', where_to_fix: 'page targeting: tella alternative',
  why: 'Why', scope: 'this page only', competitors: null, source_urls: null, ...o })
const actions = [
  item({ task: 'Add a comparison table', competitors: 'Cap, Descript, FocuSee, Loom, OBS Studio, Screen Studio', source_urls: PUPPY }),
  item({ task: 'Open each H2 with a direct answer', competitors: 'Camtasia, ScreenPal', source_urls: FVC }),
  item({ priority: 'P2', task: 'Shared: add dateModified', scope: 'shared (2 pages)', competitors: 'Loom, Camtasia', source_urls: `${PUPPY}\n${FVC}` }),
  item({ status: 'no action', task: 'no action: no source URL', competitors: 'Tella' }),
  item({ run_date: '2026-12-10', task: 'Old run item', competitors: 'Loom', source_urls: PUPPY }),
  item({ priority: 'P1', task: 'Second page-only item', competitors: 'Loom', source_urls: PUPPY }),
]

test('competitor: several names in one field, case and spaces ignored, latest run, page-only only', () => {
  const got = itemsForCompetitor(actions, '  loom ', [PUPPY])
  assert.deepEqual(got.map((r) => r.task), ['Second page-only item', 'Add a comparison table']) // P1 before P3
  assert.deepEqual(itemsForCompetitor(actions, 'Camtasia', [FVC]).map((r) => r.task), ['Open each H2 with a direct answer'])
})

test('competitor: partial names do not match ("Screen" is not "Screen Studio")', () => {
  assert.deepEqual(itemsForCompetitor(actions, 'Screen', [PUPPY]), [])
  assert.equal(itemsForCompetitor(actions, 'Screen Studio', [PUPPY]).length, 1)
})

test('competitor: link disagreement shows nothing; missing link falls back to the name', () => {
  assert.deepEqual(itemsForCompetitor(actions, 'Loom', ['https://other.example/']), [])
  assert.equal(itemsForCompetitor(actions, 'Loom', []).length, 2)
})

test('competitor: shared, "no action" and unknown competitors give the empty state', () => {
  assert.deepEqual(itemsForCompetitor(actions, 'Tella', []), [])
  assert.deepEqual(itemsForCompetitor(actions, 'Borumi', ['https://borumi.com/pricing/']), [])
  assert.deepEqual(itemsForCompetitor([], 'Loom', [PUPPY]), [])
})

test('run date line comes from the data', () => {
  assert.equal(fmtRunDate('2026-12-18'), 'Dec 18, 2026')
  assert.equal(fmtRunDate('2027-01-05'), 'Jan 5, 2027')
})

test('new screens never use the banned words', () => {
  const banned = /youtube|discussion|thread|forum|reddit|opportunit|the reason it was cited/i
  for (const f of ['../components/Actions.tsx', './actions.ts', './action-match.ts']) {
    const text = readFileSync(fileURLToPath(new URL(f, import.meta.url)), 'utf8')
    assert.ok(!banned.test(text), `${f} contains a banned word: ${text.match(banned)?.[0]}`)
  }
})
