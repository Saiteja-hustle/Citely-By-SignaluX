export function Logo({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" aria-hidden="true">
      <rect width="28" height="28" rx="7" fill="#2B4FCB" />
      <path d="M9 17.5c0-3 1.4-5.2 4-6.5M15.5 17.5c0-3 1.4-5.2 4-6.5" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" fill="none" />
    </svg>
  )
}
