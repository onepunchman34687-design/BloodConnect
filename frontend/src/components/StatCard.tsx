import type { ReactNode } from 'react';

type Tone = 'green' | 'amber' | 'slate' | 'brand';

const DOT: Record<Tone, string> = {
  green: 'bg-emerald-500',
  amber: 'bg-amber-500',
  slate: 'bg-slate-300',
  brand: 'bg-brand-600',
};

/** One small fact for the summary strip at the top of a dashboard. */
export function StatCard({
  label,
  value,
  hint,
  tone = 'slate',
  children,
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  tone?: Tone;
  children?: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-500">{label}</p>
      <p className="mt-1 flex items-center gap-2 text-sm font-semibold text-ink-900">
        <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[tone]}`} aria-hidden="true" />
        <span className="min-w-0">{value}</span>
      </p>
      {hint ? <p className="mt-0.5 text-xs text-ink-500">{hint}</p> : null}
      {children}
    </div>
  );
}
