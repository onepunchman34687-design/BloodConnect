/** Accepted against target. The width always comes from real records. */
export function ProgressBar({ accepted, target }: { accepted: number; target: number }) {
  const percent = Math.min(100, Math.round((accepted / Math.max(target, 1)) * 100));
  return (
    <div
      className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={target}
      aria-valuenow={accepted}
      aria-label="Acceptances"
    >
      <div
        className={`h-full rounded-full ${percent >= 100 ? 'bg-emerald-500' : 'bg-brand-600'}`}
        style={{ width: `${percent}%` }}
      />
    </div>
  );
}
