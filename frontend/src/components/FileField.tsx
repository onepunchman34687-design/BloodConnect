/** A styled file picker. The native input stays hidden but still works. */
export function FileField({
  id,
  accept,
  file,
  hint,
  onChange,
  required,
}: {
  id: string;
  accept: string;
  file: File | null;
  hint: string;
  onChange: (file: File | null) => void;
  required?: boolean;
}) {
  return (
    <label
      htmlFor={id}
      className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-dashed border-slate-300 bg-slate-50/60 px-3.5 py-2.5 transition hover:border-brand-400 hover:bg-brand-50/40 focus-within:ring-2 focus-within:ring-brand-500/40"
    >
      <span className="min-w-0">
        <span className="block truncate text-sm font-medium text-ink-800">
          {file ? file.name : 'No file chosen'}
        </span>
        <span className="block text-xs text-ink-500">{hint}</span>
      </span>
      <span className="shrink-0 rounded-lg bg-brand-50 px-2.5 py-1 text-xs font-semibold text-brand-800" aria-hidden="true">
        Browse
      </span>
      <input
        id={id}
        type="file"
        className="sr-only"
        accept={accept}
        required={required}
        onChange={(event) => onChange(event.target.files?.[0] ?? null)}
      />
    </label>
  );
}
