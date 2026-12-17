import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { BrandMark } from './BrandMark';
import { Disclaimer } from './Disclaimer';
import { Icon, type IconName } from './Icon';

const POINTS: Array<{ title: string; body: string; icon: IconName }> = [
  {
    icon: 'shield',
    title: 'Only verified hospitals can ask',
    body: 'A hospital submits licence documents and waits for administrator approval.',
  },
  {
    icon: 'pin',
    title: 'Approximate location only',
    body: 'Contact details stay hidden until you accept a request.',
  },
  {
    icon: 'consent',
    title: 'Consent comes first',
    body: 'No alert reaches you before you review and accept the consent terms.',
  },
];

/**
 * Shared frame for the login and registration pages: a brand panel on wide
 * screens, and the form column on every screen size.
 *
 * The form column is identical on both pages, so the two pages differ only in
 * their fields and footer link.
 */
export function AuthShell({
  eyebrow,
  title,
  subtitle,
  children,
  footer,
}: {
  eyebrow: string;
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="min-h-screen bg-canvas lg:grid lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-gradient-to-br from-brand-800 via-brand-700 to-brand-900 px-12 py-12 text-white lg:flex">
        <div
          className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-white/10 blur-2xl"
          aria-hidden="true"
        />
        <div
          className="pointer-events-none absolute -bottom-32 -left-16 h-80 w-80 rounded-full bg-brand-400/20 blur-3xl"
          aria-hidden="true"
        />

        <div className="relative">
          <Link to="/" className="inline-flex" aria-label="BloodConnect home">
            <BrandMark tone="light" />
          </Link>

          <p className="mt-14 text-[11px] font-semibold uppercase tracking-[0.18em] text-white/60">
            Donor mobilisation, done responsibly
          </p>
          <h2 className="mt-3 max-w-md text-3xl font-semibold leading-tight">
            The right donor. The right hospital. The shortest possible wait.
          </h2>
          <p className="mt-4 max-w-md text-sm leading-relaxed text-white/80">
            A verified hospital raises a request. Willing donors nearby receive an alert. Every
            response is optional, and every medical decision stays with blood-bank professionals.
          </p>

          <ul className="mt-10 space-y-5">
            {POINTS.map((point) => (
              <li key={point.title} className="flex gap-3">
                <span className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white/10 ring-1 ring-white/20">
                  <Icon name={point.icon} />
                </span>
                <span>
                  <span className="block text-sm font-semibold">{point.title}</span>
                  <span className="mt-0.5 block text-xs leading-relaxed text-white/70">
                    {point.body}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </div>

        <p className="relative max-w-md text-[11px] leading-relaxed text-white/50">
          BloodConnect does not replace e-RaktKosh, a licensed blood bank, or any medical
          professional.
        </p>
      </aside>

      <main className="flex min-h-screen flex-col px-5 py-8 sm:px-10 lg:justify-center lg:py-12">
        <div className="mb-10 lg:hidden">
          <BrandMark />
        </div>

        <div className="mx-auto w-full max-w-sm">
          <p className="eyebrow">{eyebrow}</p>
          <h1 className="mt-2 text-2xl font-semibold text-ink-900 sm:text-[28px]">{title}</h1>
          <p className="mt-2 text-sm leading-relaxed text-ink-500">{subtitle}</p>

          <div className="mt-7">{children}</div>

          {footer ? <div className="mt-6 text-sm text-ink-500">{footer}</div> : null}
        </div>

        <div className="mx-auto mt-12 w-full max-w-sm">
          <Disclaimer variant="compact" />
        </div>
      </main>
    </div>
  );
}
