export type ProcessStep = {
  title: string;
  body: string;
};

export function ProcessSteps({ steps, label }: { steps: ProcessStep[]; label?: string }) {
  return (
    <ol className="space-y-3" aria-label={label}>
      {steps.map((step, index) => (
        <li key={step.title} className="flex gap-3">
          <span
            className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand-50 text-xs font-semibold text-brand-800 ring-1 ring-brand-100"
            aria-hidden="true"
          >
            {index + 1}
          </span>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-ink-900">{step.title}</p>
            <p className="mt-0.5 text-sm leading-relaxed text-ink-600">{step.body}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}
