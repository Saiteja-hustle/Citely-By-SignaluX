# Citely database, phases 1 to 4

Built on 2026-12-21 in Supabase (project `Citely-By-SignaluX`). SQL: [`db/schema.sql`](../db/schema.sql).
`fix`, `result_log` and the own page check wait for phase 5.

Phase 1 UI adds `report` and four `keyword` columns: [`db/phase1-ui.sql`](../db/phase1-ui.sql).

## Links

- report -> keyword (`report_id`)
- keyword -> checks (`keyword_id`) -> competitor_mention (`check_id`) -> reasoning (`competitor_mention_id`)
- keyword -> action_item (`keyword_id`)
- keyword -> competitor_page_check (`keyword_id`)
- page -> competitor_page_check (`page_id`)
- page -> page_structure (`page_id`)

competitor_mention matches page by URL only. action_item keeps competitor names and URLs as text, with no link to reasoning.

## Tables

| Table | One row is |
|---|---|
| report | one user's brand: owner, brand name, website, competitors |
| keyword | one search term for a report, with clicks, CTR and a `tracked` on/off flag |
| checks | one keyword checked on Google once |
| competitor_mention | one competitor named in one check |
| page | one URL fetched at one time |
| page_structure | the layout of one fetched page |
| competitor_page_check | one reason tested on one competitor page |
| reasoning | why one competitor may have been cited for one keyword (a pattern seen on cited pages) |
| action_item | one task, or one "no action", for one keyword from one run |

## Rules

- Every `_id` points to a row that exists.
- Seven tables only accept new rows. `keyword` stays editable.
- Row level security is on for all 9 tables.
- A logged-in user reads and changes only their own `report` and its `keyword` rows. The other 7 tables have no access rules yet, so the app cannot read them.
- The app writes `keyword.report_name` as `report-<report id>`.
- The rubric stays in files.
- Only `step6-checks-v1` reasoning is loaded.

## Adding new runs

The pipeline still writes files. After **every** run:

```bash
python3 ~/citely-load/sync_runs.py --preview   # counts only
python3 ~/citely-load/sync_runs.py             # adds new rows
```

- Reasoning files are overwritten by later runs, so sync each time.
- Page check results that change without a new page fetch are not added.
- Action items rewritten on the same date keep the first version.

The scripts read `~/Citely-By-SignaluX/data` and a `supabase.env` file next to them
(`SUPABASE_SECRET_KEY=...`). Never commit that file.
`db/load_past_runs.py` was the one-time first load. It stops if the tables already have rows.

## Questions (PRD 1, 2, 4, 5)

Change the keyword as needed.

**1. Is the brand named right now?**

```sql
select k.keyword, c.checked_at, c.overview_present, c.named
from keyword k
join checks c on c.keyword_id = k.id
where k.keyword = 'screen studio alternative'
order by c.checked_at desc
limit 1;
```

**2. Why are we losing it, and what is the fix?**

```sql
select a.priority, a.task, a.why, a.where_to_fix, a.pages_backing, a.competitors, a.source_urls
from keyword k
join action_item a on a.keyword_id = k.id
where k.keyword = 'screen studio alternative'
  and a.status = 'action'
  and a.run_date = (select max(run_date) from action_item where keyword_id = k.id);
```

**4. Which competitors are there, and from what kind of source?**

```sql
select m.name, m.source_type, m.source_url, m.has_citation, m.found_by
from keyword k
join checks c on c.keyword_id = k.id
join competitor_mention m on m.check_id = c.id
where k.keyword = 'screen studio alternative'
  and c.checked_at = (select max(checked_at) from checks where keyword_id = k.id)
order by m.name;
```

**5. Has this gap shown up before?**

```sql
select c.checked_at, c.overview_present, c.named
from keyword k
join checks c on c.keyword_id = k.id
where k.keyword = 'screen studio alternative'
order by c.checked_at;
```

Questions 3 and 6 need `fix` and `result_log` (phase 5).
