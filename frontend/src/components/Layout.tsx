import { type ReactNode, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { roleLabel } from '../lib/roles';
import { BrandMark } from './BrandMark';
import { Disclaimer } from './Disclaimer';
import { Icon } from './Icon';

const PUBLIC_LINKS = [
  { to: '/awareness', label: 'Awareness' },
  { to: '/community', label: 'Community' },
  { to: '/map', label: 'Map' },
  { to: '/components', label: 'Components' },
];

function navLinkClass({ isActive }: { isActive: boolean }, extra = ''): string {
  return `rounded-lg px-2.5 py-1.5 transition-colors ${extra} ${
    isActive ? 'bg-brand-50 font-medium text-brand-800' : 'hover:bg-slate-100 hover:text-ink-900'
  }`;
}

function initials(email: string): string {
  const name = email.split('@')[0] ?? '';
  const parts = name.split(/[._-]/).filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return name.slice(0, 2).toUpperCase() || 'BC';
}

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-canvas">
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/85 backdrop-blur">
        <div className="mx-auto flex h-16 w-full max-w-shell items-center justify-between gap-4 px-4 sm:px-6">
          <BrandMark />
          <nav className="hidden items-center gap-1 text-sm text-ink-600 sm:flex" aria-label="Public sections">
            {PUBLIC_LINKS.map((link) => (
              <NavLink key={link.to} to={link.to} className={(state) => navLinkClass(state)}>
                {link.label}
              </NavLink>
            ))}
          </nav>

          {user ? (
            <div className="flex items-center gap-2 sm:gap-3">
              <div className="flex items-center gap-2.5 rounded-full border border-slate-200 bg-white py-1 pl-1 pr-3">
                <span
                  className="grid h-8 w-8 place-items-center rounded-full bg-brand-700 text-[11px] font-semibold text-white"
                  aria-hidden="true"
                >
                  {initials(user.email)}
                </span>
                <span className="hidden leading-tight sm:block">
                  <span className="block max-w-[190px] truncate text-xs font-medium text-ink-700">
                    {user.email}
                  </span>
                  <span className="block text-[10px] font-semibold uppercase tracking-wider text-ink-500">
                    {roleLabel(user.role)}
                  </span>
                </span>
              </div>

              <button
                type="button"
                className="btn-ghost px-3 text-sm"
                onClick={handleLogout}
                disabled={loggingOut}
                aria-label="Log out"
              >
                <Icon name="logout" />
                <span className="hidden sm:inline">{loggingOut ? 'Logging out…' : 'Log out'}</span>
              </button>
            </div>
          ) : null}
        </div>
        <nav className="flex items-center gap-1 overflow-x-auto border-t border-slate-100 px-4 py-1.5 text-sm text-ink-600 sm:hidden" aria-label="Public sections">
          {PUBLIC_LINKS.map((link) => (
            <NavLink key={link.to} to={link.to} className={(state) => navLinkClass(state, 'shrink-0')}>
              {link.label}
            </NavLink>
          ))}
        </nav>
      </header>

      <main className="animate-fade-up mx-auto w-full max-w-shell flex-1 px-4 py-8 sm:px-6 sm:py-10">{children}</main>

      <footer className="mt-4 border-t border-slate-200/80 bg-white/60">
        <div className="mx-auto w-full max-w-shell space-y-3 px-4 py-8 sm:px-6">
          <Disclaimer />
          <div className="flex flex-col gap-1 text-xs text-ink-500 sm:flex-row sm:items-center sm:justify-between">
            <p>BloodConnect — an academic demonstration project.</p>
            <p>Donor participation is always voluntary.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
