-- Citely database, phases 1 to 4. Run once, on an empty Supabase project.
-- fix, result_log and the own page check wait for phase 5.

create table keyword (
  id           bigint generated always as identity primary key,
  report_name  text not null,
  keyword      text not null,
  impressions  integer,
  position     numeric,
  unique (report_name, keyword)
);

alter table keyword enable row level security;

create table checks (
  id                        bigint generated always as identity primary key,
  keyword_id                bigint not null references keyword (id),
  checked_at                timestamptz not null,
  status_code               integer,
  status_message            text,
  cost                      numeric,
  overview_present          boolean not null,
  asynchronous_ai_overview  boolean,
  named                     boolean not null,
  raw_response              jsonb not null,
  unique (keyword_id, checked_at)
);

alter table checks enable row level security;

create table competitor_mention (
  id                       bigint generated always as identity primary key,
  check_id                 bigint not null references checks (id),
  name                     text not null,
  source_name              text,
  source_title             text,
  source_url               text,
  source_type              text,
  has_citation             boolean,
  found_by                 text not null check (found_by in ('ai', 'list')),
  is_search_keyword        boolean,
  recurring                boolean,
  recurrence_days          integer,
  recurrence_checked_days  integer,
  unique (check_id, name, found_by)
);

alter table competitor_mention enable row level security;

create table page (
  id            bigint generated always as identity primary key,
  url           text not null,
  resolved_url  text,
  fetched_at    timestamptz not null,
  ok            boolean not null,
  status_code   integer,
  error         text,
  title         text,
  text          text,
  word_count    integer,
  unique (url, fetched_at)
);

alter table page enable row level security;

create table page_structure (
  id                bigint generated always as identity primary key,
  page_id           bigint not null unique references page (id),
  title             text,
  meta_description  text,
  canonical         text,
  robots_meta       text,
  headings          jsonb,
  lists             jsonb,
  tables            jsonb,
  faq               jsonb,
  dates             jsonb,
  schema            jsonb,
  author            jsonb,
  links             jsonb
);

alter table page_structure enable row level security;

create table competitor_page_check (
  id            bigint generated always as identity primary key,
  page_id       bigint not null references page (id),
  keyword_id    bigint not null references keyword (id),
  reason_id     text not null,
  checker_type  text,
  use_as        text,
  status        text not null check (status in ('pass', 'fail', 'unknown', 'info', 'no_check', 'needs_llm', 'na')),
  value         jsonb,
  note          text,
  unique (page_id, keyword_id, reason_id)
);

alter table competitor_page_check enable row level security;

create table reasoning (
  id                     bigint generated always as identity primary key,
  competitor_mention_id  bigint not null references competitor_mention (id),
  created_at             timestamptz default now(),
  bucket                 text,
  page_fetch_ok          boolean,
  page_fetch_error       text,
  llm_called             boolean,
  skip_reason            text,
  model                  text,
  pipeline               text,
  grounded               boolean,
  cited_fact             text,
  cited_chunk_id         text,
  used_chunk_ids         jsonb,
  my_read                text,
  passed_reasons         jsonb,
  verdict                text,
  notes                  jsonb,
  rubric_version         text,
  source_version         text
);

alter table reasoning enable row level security;

create table action_item (
  id                 bigint generated always as identity primary key,
  keyword_id         bigint not null references keyword (id),
  run_date           date not null,
  status             text not null check (status in ('action', 'no action')),
  priority           text,
  task               text,
  why                text,
  where_to_fix       text,
  based_on_chunk_id  text,
  cited_fact         text,
  pages_backing      integer,
  scope              text,
  competitors        text,
  source_urls        text,
  verdict            text,
  notes              text
);

alter table action_item enable row level security;

-- A real action cannot be saved twice. 'no action' rows are not restricted.
create unique index action_item_once
  on action_item (keyword_id, run_date, based_on_chunk_id)
  where status = 'action';

-- Append-only lock. keyword is left out so it stays editable.
create function block_changes() returns trigger language plpgsql as $$
begin
  raise exception '% only accepts new rows', tg_table_name;
end;
$$;

create trigger no_change before update or delete or truncate on checks
  for each statement execute function block_changes();
create trigger no_change before update or delete or truncate on competitor_mention
  for each statement execute function block_changes();
create trigger no_change before update or delete or truncate on page
  for each statement execute function block_changes();
create trigger no_change before update or delete or truncate on page_structure
  for each statement execute function block_changes();
create trigger no_change before update or delete or truncate on competitor_page_check
  for each statement execute function block_changes();
create trigger no_change before update or delete or truncate on reasoning
  for each statement execute function block_changes();
create trigger no_change before update or delete or truncate on action_item
  for each statement execute function block_changes();
