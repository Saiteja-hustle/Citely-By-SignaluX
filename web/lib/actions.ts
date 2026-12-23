// Reads the Actions tab (keyword_top_pick) and the competitor action items (action_item).
// Only reads. db/phase4-top-pick.sql and db/phase4-ui.sql limit every read to your own report.
import type { SupabaseClient } from '@supabase/supabase-js'
import type { ActionRow, TopPickRow } from '@/lib/action-match'

export async function topPickFor(supabase: SupabaseClient, keywordId: number): Promise<TopPickRow[]> {
  const { data, error } = await supabase.from('keyword_top_pick')
    .select('rank, priority, task, where_to_fix, why, run_date')
    .eq('keyword_id', keywordId).order('run_date', { ascending: false }).order('rank')
  if (error) throw error
  return (data ?? []) as TopPickRow[]
}

// competitors, source_urls and scope are read only to match a row to a competitor; they are never shown.
export async function actionItemsFor(supabase: SupabaseClient, keywordId: number): Promise<ActionRow[]> {
  const { data, error } = await supabase.from('action_item')
    .select('id, run_date, status, priority, task, where_to_fix, why, scope, competitors, source_urls')
    .eq('keyword_id', keywordId).order('run_date', { ascending: false }).order('id')
  if (error) throw error
  return (data ?? []) as ActionRow[]
}
