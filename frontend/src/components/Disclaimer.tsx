import { Icon } from './Icon';

/**
 * The medical disclaimer must appear wherever matching results and blood
 * requests are shown. BloodConnect never decides medical eligibility,
 * compatibility or transfusion suitability.
 */
export function Disclaimer({ variant = 'full' }: { variant?: 'full' | 'compact' }) {
  if (variant === 'compact') {
    return (
      <p className="text-xs leading-relaxed text-ink-500">
        <span className="font-semibold text-ink-600">Medical disclaimer.</span> BloodConnect does
        not decide who may donate and does not confirm blood compatibility. All screening,
        compatibility testing and transfusion decisions belong to licensed blood-bank
        professionals.
      </p>
    );
  }

  return (
    <aside
      className="flex gap-3 rounded-2xl border border-amber-200/80 bg-amber-50/70 p-4 sm:p-5"
      aria-label="Medical disclaimer"
    >
      <Icon name="warning" className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
      <div className="text-sm leading-relaxed text-amber-900">
        <p className="font-semibold">Medical disclaimer</p>
        <p className="mt-1">
          BloodConnect only helps a verified hospital reach willing donors. BloodConnect does not
          decide who may donate, does not confirm blood compatibility, and does not replace a blood
          bank. All eligibility checks, screening, compatibility testing and transfusion decisions
          belong to licensed blood-bank professionals.
        </p>
      </div>
    </aside>
  );
}
