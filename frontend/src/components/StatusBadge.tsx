import type { ReactNode } from 'react';

type Tone = 'amber' | 'green' | 'slate' | 'brand';

const TONE_CLASS: Record<Tone, string> = {
  amber: 'pill-amber',
  green: 'pill-green',
  slate: 'pill-slate',
  brand: 'pill-brand',
};

export function StatusBadge({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className={TONE_CLASS[tone]}>
      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-70" aria-hidden="true" />
      {children}
    </span>
  );
}
