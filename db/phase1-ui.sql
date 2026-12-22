-- Citely phase 1 UI: one report per user, prompt picking, access rules.
-- Run once in the Supabase SQL Editor, after db/schema.sql.
-- The app writes keyword.report_name as 'report-<report id>' so two users never collide.

create table report (
  id           bigint generated always as identity primary key,
  owner_id     uuid not null default auth.uid() references auth.users (id),
  brand_name   text not null,
  website      text not null,
  competitors  text[] not null default '{}',
  created_at   timestamptz not null default now(),
  unique (owner_id)
);

alter table report enable row level security;

alter table keyword
  add column report_id  bigint references report (id),
  add column clicks     integer,
  add column ctr        numeric,
  add column tracked    boolean not null default false;

create unique index keyword_report_keyword on keyword (report_id, keyword);

grant select, insert, update on report, keyword to authenticated;

-- A user reads, adds and changes only their own report.
create policy report_own_read   on report for select to authenticated
  using (owner_id = (select auth.uid()));
create policy report_own_add    on report for insert to authenticated
  with check (owner_id = (select auth.uid()));
create policy report_own_change on report for update to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));

-- A user reads, adds and changes only keywords in their own report.
create policy keyword_own_read   on keyword for select to authenticated
  using (report_id in (select id from report where owner_id = (select auth.uid())));
create policy keyword_own_add    on keyword for insert to authenticated
  with check (report_id in (select id from report where owner_id = (select auth.uid())));
create policy keyword_own_change on keyword for update to authenticated
  using (report_id in (select id from report where owner_id = (select auth.uid())))
  with check (report_id in (select id from report where owner_id = (select auth.uid())));
