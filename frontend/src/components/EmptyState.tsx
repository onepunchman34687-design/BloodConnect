import type { ReactNode } from 'react';
import { Icon, type IconName } from './Icon';

/** A short, calm message for a list that has nothing in it yet. */
export function EmptyState({
  icon = 'info',
  title,
  hint,
  children,
}: {
  icon?: IconName;
  title: string;
  hint?: string;
  children?: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/50 px-4 py-6 text-center">
      <span className="mx-auto grid h-10 w-10 place-items-center rounded-full bg-white text-ink-500 ring-1 ring-slate-200">
        <Icon name={icon} className="h-5 w-5" />
      </span>
      <p className="mt-2.5 text-sm font-medium text-ink-700">{title}</p>
      {hint ? <p className="mx-auto mt-1 max-w-sm text-xs leading-relaxed text-ink-500">{hint}</p> : null}
      {children ? <div className="mt-3 flex justify-center gap-2">{children}</div> : null}
    </div>
  );
}
