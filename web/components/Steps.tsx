// The top bar on screens 3 to 5: logo and "1 Brand · 2 Upload report · 3 Pick prompts".
import { Logo } from './Logo'

const STEPS = ['Brand', 'Upload report', 'Pick prompts']

export function Steps({ current }: { current: 1 | 2 | 3 }) {
  return (
    <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16, padding: '16px 32px', background: '#fff', borderBottom: '1px solid #E3E6EB' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <Logo />
        <span style={{ fontSize: 17, fontWeight: 700 }}>Citely</span>
      </div>
      <ol style={{ display: 'flex', gap: 20, listStyle: 'none', margin: 0, padding: 0, fontSize: 14, flexWrap: 'wrap' }}>
        {STEPS.map((name, i) => {
          const n = i + 1
          const done = n < current
          const now = n === current
          const dot: React.CSSProperties = { width: 22, height: 22, borderRadius: '50%', fontSize: 12, display: 'flex', alignItems: 'center', justifyContent: 'center', boxSizing: 'border-box' }
          return (
            <li key={name} aria-current={now ? 'step' : undefined} style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: now ? 600 : 400, color: now ? '#15171C' : '#555D6B' }}>
              {done ? (
                <span style={{ ...dot, background: '#E6EBFA', color: '#2B4FCB' }}>
                  <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 6.2l2.3 2.3 4.7-5" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" /></svg>
                </span>
              ) : now ? (
                <span style={{ ...dot, background: '#2B4FCB', color: '#fff' }}>{n}</span>
              ) : (
                <span style={{ ...dot, border: '1px solid #CDD2DA' }}>{n}</span>
              )}
              {name}
            </li>
          )
        })}
      </ol>
    </header>
  )
}
