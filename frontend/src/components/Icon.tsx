import type { ReactNode } from 'react';

/**
 * One outline icon set for the whole app.
 *
 * All icons use the same stroke width and the same box, so they line up in
 * lists and buttons. The filled brand drop lives in BrandMark instead.
 */
const PATHS: Record<string, ReactNode> = {
  drop: <path d="M12 3.2c3.2 3.9 5.4 6.6 5.4 9.1a5.4 5.4 0 1 1-10.8 0c0-2.5 2.2-5.2 5.4-9.1Z" />,
  shield: (
    <>
      <path d="M12 3 4.8 5.9v5.3c0 4 3 7.3 7.2 8.7 4.2-1.4 7.2-4.7 7.2-8.7V5.9L12 3Z" />
      <path d="m9 11.6 2.1 2.1 3.9-3.9" />
    </>
  ),
  pin: (
    <>
      <path d="M12 20.4c4.1-3.4 6.4-6.4 6.4-9.7A6.4 6.4 0 0 0 5.6 10.7c0 3.3 2.3 6.3 6.4 9.7Z" />
      <circle cx="12" cy="10.5" r="2.2" />
    </>
  ),
  consent: (
    <>
      <path d="M9.5 4.6H8A1.5 1.5 0 0 0 6.5 6v13A1.5 1.5 0 0 0 8 20.5h8a1.5 1.5 0 0 0 1.5-1.5V6A1.5 1.5 0 0 0 16 4.6h-1.5" />
      <path d="M9.5 3h5v3.2h-5z" />
      <path d="m9.4 12.6 1.7 1.7 3.5-3.5" />
    </>
  ),
  building: (
    <path d="M4 20.5V5.2A1.2 1.2 0 0 1 5.2 4h7.6a1.2 1.2 0 0 1 1.2 1.2v15.3M16 9.5h2.8a1.2 1.2 0 0 1 1.2 1.2v9.8M3 20.5h18M8 8.5h2M9 7.5v2M8 13h2M9 12v2" />
  ),
  warning: (
    <path d="M12 8.6v4.2m0 3.4h.01M10.2 4 2.6 17.1a1.9 1.9 0 0 0 1.6 2.9h15.6a1.9 1.9 0 0 0 1.6-2.9L13.8 4a1.9 1.9 0 0 0-3.6 0Z" />
  ),
  info: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5m0-8.4h.01" />
    </>
  ),
  check: <path d="m5 12.6 4.2 4.2L19 7" />,
  logout: <path d="M15 17.2 20 12l-5-5.2M20 12H9M13 4H6.5A1.5 1.5 0 0 0 5 5.5v13A1.5 1.5 0 0 0 6.5 20H13" />,
};

export type IconName = keyof typeof PATHS;

export function Icon({ name, className = 'h-4 w-4' }: { name: IconName; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {PATHS[name]}
    </svg>
  );
}
