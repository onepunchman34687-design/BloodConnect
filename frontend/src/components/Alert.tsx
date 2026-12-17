import type { ReactNode } from 'react';
import { Icon, type IconName } from './Icon';

type Tone = 'error' | 'info' | 'success' | 'warn';

const TONE_CLASS: Record<Tone, string> = {
  error: 'alert-error',
  info: 'alert-info',
  success: 'alert-success',
  warn: 'alert-warn',
};

const TONE_ICON: Record<Tone, IconName> = {
  error: 'warning',
  info: 'info',
  success: 'check',
  warn: 'warning',
};

export function Alert({ tone = 'info', title, children }: {
  tone?: Tone;
  title?: string;
  children: ReactNode;
}) {
  return (
    <div className={TONE_CLASS[tone]} role={tone === 'error' ? 'alert' : 'status'}>
      <Icon name={TONE_ICON[tone]} className="mt-0.5 h-4 w-4 shrink-0" />
      <div>
        {title ? <p className="font-semibold">{title}</p> : null}
        <div className={title ? 'mt-0.5' : undefined}>{children}</div>
      </div>
    </div>
  );
}
