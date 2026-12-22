-- Citely phase 3 UI: the app may read reasoning rows of the user's own report.
-- Run once in the Supabase SQL Editor, after db/schema.sql, db/phase1-ui.sql and db/phase2-ui.sql.
-- It only adds a read rule. It changes no data and no existing rule.
-- The app gets no access to page, page_structure or competitor_page_check.
-- The worker (worker.py) uses the secret key, so these rules do not apply to it.

-- 1. The app may read reasoning (row level security still limits which rows).
grant select on reasoning to authenticated;

-- 2. A user reads only reasoning of competitor mentions in their own checks.
create policy reasoning_own_read on reasoning for select to authenticated
  using (competitor_mention_id in (
    select m.id from competitor_mention m
    join checks c on c.id = m.check_id
    join keyword k on k.id = c.keyword_id
    join report r on r.id = k.report_id
    where r.owner_id = (select auth.uid())
  ));
