-- Citely phase 4: the keyword Top 5 (draft_action_items.py -> keyword_top5.csv) gets its own table.
-- Run once in the Supabase SQL Editor, after db/schema.sql and db/phase1/2/3-ui.sql.
-- It adds one table. It changes no data and no existing table or rule.
-- The loader (db/load_past_runs.py --top-pick) uses the secret key, so these rules do not apply to it.

create table keyword_top_pick (
  id             bigint generated always as identity primary key,
  keyword_id     bigint not null references keyword (id),
  run_date       date not null,
  rank           integer not null,
  priority       text,
  type           text not null check (type in ('content', 'technical')),
  task           text,
  why            text,
  where_to_fix   text,
  based_on       text,
  pages_backing  integer,
  scope          text,
  competitors    text,
  source_urls    text,
  unique (keyword_id, run_date, rank)
);

alter table keyword_top_pick enable row level security;

-- Rows are only added, never changed or deleted (same as the other result tables).
create trigger no_change before update or delete or truncate on keyword_top_pick
  for each statement execute function block_changes();

-- The app may read it (row level security still limits which rows).
grant select on keyword_top_pick to authenticated;

-- A user reads only the Top 5 of keywords in their own report.
create policy keyword_top_pick_own_read on keyword_top_pick for select to authenticated
  using (keyword_id in (
    select k.id from keyword k
    join report r on r.id = k.report_id
    where r.owner_id = (select auth.uid())
  ));
