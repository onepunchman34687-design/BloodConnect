export function MapLegend() {
  return (
    <ul
      className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-500"
      aria-label="Map legend"
    >
      <li className="flex items-center gap-1.5">
        <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" aria-hidden="true" />
        Verified hospital
      </li>
      <li className="flex items-center gap-1.5">
        <span className="h-2.5 w-2.5 rounded-full bg-brand-700" aria-hidden="true" />
        Active request
      </li>
    </ul>
  );
}
