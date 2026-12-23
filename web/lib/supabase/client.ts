// Supabase connection for the browser.
// Uses the publishable key only. The access rules in db/phase1-ui.sql
// make sure each user sees only their own rows.
import { createBrowserClient } from '@supabase/ssr'

export function supabaseBrowser() {
  return createBrowserClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!
  )
}
