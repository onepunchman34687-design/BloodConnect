/** A simple placeholder while a page loads real data. */
export function Skeleton({ lines = 3, title = true }: { lines?: number; title?: boolean }) {
  return (
    <section className="card" aria-hidden="true">
      <div className="card-body animate-pulse space-y-3">
        {title ? <div className="h-4 w-40 rounded bg-slate-200" /> : null}
        {Array.from({ length: lines }).map((_, index) => (
          <div
            key={index}
            className="h-3 rounded bg-slate-100"
            style={{ width: `${70 + ((index * 13) % 25)}%` }}
          />
        ))}
      </div>
    </section>
  );
}
