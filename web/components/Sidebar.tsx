'use client'
// The left menu on the dashboard and prompt detail (design screens 6 and 7).
// Only items that work today. "Actions" comes back in phase 4.
import { usePathname } from 'next/navigation'
import { Logo } from './Logo'

const ITEMS = [
  { href: '/dashboard', label: 'Dashboard', match: ['/dashboard', '/prompt'],
    icon: <><rect x="2.5" y="2.5" width="5.5" height="5.5" rx="1" /><rect x="10" y="2.5" width="5.5" height="5.5" rx="1" /><rect x="2.5" y="10" width="5.5" height="5.5" rx="1" /><rect x="10" y="10" width="5.5" height="5.5" rx="1" /></> },
  { href: '/pick', label: 'Prompts', match: ['/pick'],
    icon: <><circle cx="8" cy="8" r="5" /><path d="M12 12l3.5 3.5" strokeLinecap="round" /></> },
  { href: '/brand', label: 'Settings', match: ['/brand'],
    icon: <><circle cx="9" cy="9" r="2.5" /><path d="M9 1.8v2.4M9 13.8v2.4M1.8 9h2.4M13.8 9h2.4M3.9 3.9l1.7 1.7M12.4 12.4l1.7 1.7M3.9 14.1l1.7-1.7M12.4 5.6l1.7-1.7" strokeLinecap="round" /></> },
]

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname()
  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexWrap: 'wrap' }}>
      <nav aria-label="Main" style={{ flex: '1 1 220px', maxWidth: '100%', background: '#fff', borderRight: '1px solid #E3E6EB', padding: '20px 14px', boxSizing: 'border-box', display: 'flex', flexDirection: 'column', gap: 4 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '0 12px 20px' }}>
          <Logo /><span style={{ fontSize: 17, fontWeight: 700 }}>Citely</span>
        </div>
        {ITEMS.map((it) => {
          const on = it.match.some((m) => path.startsWith(m))
          return (
            <a key={it.href} className="nav" href={it.href} aria-current={on ? 'page' : undefined}
              style={on ? { background: '#E6EBFA', color: '#1E3A9E' } : undefined}>
              <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">{it.icon}</svg>
              {it.label}
            </a>
          )
        })}
      </nav>
      <main style={{ flex: '999 1 560px', minWidth: 0, padding: 32, boxSizing: 'border-box' }}>
        <div style={{ maxWidth: 1040, margin: '0 auto' }}>{children}</div>
      </main>
    </div>
  )
}
