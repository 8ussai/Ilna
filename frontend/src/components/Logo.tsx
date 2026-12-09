// The ILNA mark: a sand tile with an ink "i" whose dot is the brand blue.
// The colors are fixed (not theme tokens) so the mark looks the same everywhere; public/favicon.svg matches it.
export function LogoMark({ className = 'size-9' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#d8cbb3" />
      <rect x="13" y="13" width="6" height="12.5" rx="3" fill="#1e1e1c" />
      <circle cx="16" cy="8.25" r="3.25" fill="#2f6bff" />
    </svg>
  )
}
