/** The BloodConnect mark: a drop with a cross on a rounded tile. */
export function BrandMark({
  tone = 'default',
  compact = false,
}: {
  /** default: on light surfaces. light: on the crimson brand panel. */
  tone?: 'default' | 'light';
  compact?: boolean;
}) {
  const light = tone === 'light';

  return (
    <span className="flex items-center gap-2.5">
      <span
        className={
          light
            ? 'grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white/15 ring-1 ring-white/25'
            : 'grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-brand-600 to-brand-800 ring-1 ring-brand-900/10'
        }
        aria-hidden="true"
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5 text-white">
          <path d="M12 2.8c3.6 4.2 5.9 7.1 5.9 9.9a5.9 5.9 0 1 1-11.8 0c0-2.8 2.3-5.7 5.9-9.9Z" />
          <path
            d="M11 9.2h2v2.2h2.2v2H13v2.2h-2v-2.2H8.8v-2H11V9.2Z"
            className="text-brand-800"
            fill="currentColor"
          />
        </svg>
      </span>
      {compact ? null : (
        <span className="leading-tight">
          <span
            className={`block font-semibold tracking-tight ${light ? 'text-base text-white' : 'text-[15px] text-ink-900'}`}
          >
            BloodConnect
          </span>
          <span
            className={`block text-[11px] font-medium ${light ? 'text-white/70' : 'text-ink-500'}`}
          >
            Verified donor mobilisation
          </span>
        </span>
      )}
    </span>
  );
}
