-- Citely phase 4 UI: the app may read action items of the user's own report.
-- Run once in the Supabase SQL Editor, after db/phase4-top-pick.sql.
-- It only adds a read rule. It changes no data and no existing rule.
-- The loader (db/load_past_runs.py) uses the secret key, so these rules do not apply to it.

-- 1. The app may read action_item (row level security still limits which rows).
grant select on action_item to authenticated;

-- 2. A user reads only action items of keywords in their own report.
create policy action_item_own_read on action_item for select to authenticated
  using (keyword_id in (
    select k.id from keyword k
    join report r on r.id = k.report_id
    where r.owner_id = (select auth.uid())
  ));
