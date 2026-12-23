// Loads the logged-in user's report (brand). Returns null if there is none yet.
import type { SupabaseClient } from '@supabase/supabase-js'

export type Report = {
  id: number
  brand_name: string
  website: string
  competitors: string[]
}

export async function getMyReport(supabase: SupabaseClient): Promise<Report | null> {
  const { data, error } = await supabase
    .from('report')
    .select('id, brand_name, website, competitors')
    .maybeSingle()
  if (error) throw error
  return data
}

// keyword.report_name must be filled. It uses the report id, so two users never collide.
export const reportName = (reportId: number) => `report-${reportId}`
