import type { ReactNode } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import { useAuth, type Role } from '../context/AuthContext';
import { HOME_BY_ROLE, roleLabel } from '../lib/roles';
import { Icon } from './Icon';
import { Layout } from './Layout';
import { LoadingScreen } from './LoadingScreen';

/**
 * Frontend route guard. It improves the user experience only.
 * The server checks the role again on every API call.
 */
export function ProtectedRoute({
  roles,
  children,
}: {
  roles?: Role[];
  children: ReactNode;
}) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) return <LoadingScreen label="Checking your session…" />;

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  if (roles && !roles.includes(user.role)) {
    return (
      <Layout>
        <div className="mx-auto max-w-lg">
          <div className="card">
            <div className="card-body py-10 text-center">
              <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-amber-100 text-amber-800">
                <Icon name="warning" className="h-6 w-6" />
              </span>
              <h1 className="mt-4 text-lg font-semibold text-ink-900">
                This page is not for your account
              </h1>
              <p className="mt-2 text-sm leading-relaxed text-ink-500">
                You are signed in as {roleLabel(user.role).toLowerCase()}. Open the page for your
                own role, or log out and sign in with the correct account.
              </p>
              <Link className="btn-primary mt-6 inline-flex" to={HOME_BY_ROLE[user.role]}>
                Go to my home page
              </Link>
            </div>
          </div>
        </div>
      </Layout>
    );
  }

  return <>{children}</>;
}
