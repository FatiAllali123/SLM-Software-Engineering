import type { ReactNode } from 'react'

/**
 * Icônes en SVG (traits fins, style uniforme), sans bibliothèque externe.
 * Aucune donnée venant de l'API n'entre dans ces dessins : ce sont des formes fixes.
 */
const PATHS: Record<string, ReactNode> = {
  analyze: (
    <>
      <circle cx="11" cy="11" r="6.5" />
      <path d="M16 16l4.5 4.5" />
      <path d="M8.5 11h5M11 8.5v5" />
    </>
  ),
  tests: (
    <>
      <path d="M9 3h6M10 3v5.5L5.2 17a2.2 2.2 0 0 0 1.9 3.3h9.8a2.2 2.2 0 0 0 1.9-3.3L14 8.5V3" />
      <path d="M7.5 14h9" />
    </>
  ),
  review: (
    <>
      <circle cx="6" cy="6" r="2.2" />
      <circle cx="6" cy="18" r="2.2" />
      <circle cx="18" cy="18" r="2.2" />
      <path d="M6 8.2v7.6M18 15.8V10a3 3 0 0 0-3-3h-3m0 0 2.2-2.2M12 7l2.2 2.2" />
    </>
  ),
  devops: (
    <>
      <rect x="3" y="4" width="18" height="6.5" rx="1.6" />
      <rect x="3" y="13.5" width="18" height="6.5" rx="1.6" />
      <path d="M7 7.2h.01M7 16.8h.01M11 7.2h6M11 16.8h6" />
    </>
  ),
  execute: (
    <>
      <rect x="3" y="4" width="18" height="16" rx="2.2" />
      <path d="M8 10l3 2.5L8 15M13 15h3.5" />
    </>
  ),
  code: <path d="M8.5 7 3.5 12l5 5M15.5 7l5 5-5 5M13.5 5l-3 14" />,
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  close: <path d="M6 6l12 12M18 6 6 18" />,
  alert: (
    <>
      <path d="M12 4 2.8 19.5h18.4L12 4Z" />
      <path d="M12 10v4.2M12 17h.01" />
    </>
  ),
}

export type IconName = keyof typeof PATHS

export function Icon({ name, size = 20, title }: { name: IconName; size?: number; title?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.7}
      strokeLinecap="round"
      strokeLinejoin="round"
      role={title ? 'img' : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      focusable="false"
      style={{ verticalAlign: '-0.2em', flex: 'none' }}
    >
      {title ? <title>{title}</title> : null}
      {PATHS[name]}
    </svg>
  )
}
