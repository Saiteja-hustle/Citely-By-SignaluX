'use client'
// Sends a logged-in user to the first step they have not finished.
import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { supabaseBrowser } from '@/lib/supabase/client'
import { getMyReport } from '@/lib/report'

export default function Home() {
  const router = useRouter()
  const [error, setError] = useState('')

  useEffect(() => {
    const supabase = supabaseBrowser()
    ;(async () => {
      try {
        const report = await getMyReport(supabase)
        if (!report) return router.replace('/brand')
        const { count, error } = await supabase
          .from('keyword')
          .select('id', { count: 'exact', head: true })
          .eq('report_id', report.id)
        if (error) throw error
        if (!count) return router.replace('/upload')
        const tracked = await supabase
          .from('keyword')
          .select('id', { count: 'exact', head: true })
          .eq('report_id', report.id)
          .eq('tracked', true)
        if (tracked.error) throw tracked.error
        router.replace(tracked.count ? '/dashboard' : '/pick')
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      }
    })()
  }, [router])

  return (
    <main style={{ padding: 48, textAlign: 'center' }}>
      {error ? <p className="err">Could not load your account: {error}</p> : <p className="muted">Loading…</p>}
    </main>
  )
}
