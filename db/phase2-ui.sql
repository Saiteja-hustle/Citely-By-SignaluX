-- Citely phase 2 UI: the run table and read rules for results.
-- Run once in the Supabase SQL Editor, after db/schema.sql and db/phase1-ui.sql.
-- The worker (worker.py) uses the secret key, so these rules do not apply to it.

-- 1. One row per "Check now" click. The worker moves it from queued to done or failed.
create table run (
  id            bigint generated always as identity primary key,
  report_id     bigint not null references report (id),
  status        text not null default 'queued'
                check (status in ('queued', 'running', 'done', 'failed')),
  requested_at  timestamptz not null default now(),
  started_at    timestamptz,
  finished_at   timestamptz,
  error         text
);

alter table run enable row level security;

-- One open run per report: a second queued or running run is refused.
-- The app shows "A check is already running" when it hits this rule.
create unique index run_one_open on run (report_id)
  where status in ('queued', 'running');

-- 2. What the app may do. The app may only fill report_id when it adds a run;
--    every other column takes its default (status 'queued', requested_at now).
grant select on run, checks, competitor_mention to authenticated;
grant insert (report_id) on run to authenticated;

-- 3. A user reads only runs of their own report.
create policy run_own_read on run for select to authenticated
  using (report_id in (select id from report where owner_id = (select auth.uid())));

-- 4. A user adds a run only for their own report, and only as queued.
create policy run_own_add on run for insert to authenticated
  with check (
    status = 'queued'
    and report_id in (select id from report where owner_id = (select auth.uid()))
  );

-- 5. A user reads only checks of keywords in their own report.
create policy checks_own_read on checks for select to authenticated
  using (keyword_id in (
    select k.id from keyword k
    join report r on r.id = k.report_id
    where r.owner_id = (select auth.uid())
  ));

-- 6. A user reads only competitor mentions of their own checks.
create policy competitor_mention_own_read on competitor_mention for select to authenticated
  using (check_id in (
    select c.id from checks c
    join keyword k on k.id = c.keyword_id
    join report r on r.id = k.report_id
    where r.owner_id = (select auth.uid())
  ));
