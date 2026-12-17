import { useAuth } from '../context/AuthContext';
import { formatDate, formatDateTime } from '../lib/format';
import { roleLabel } from '../lib/roles';
import { StatusBadge } from './StatusBadge';

function Row({ label, value, title }: { label: string; value: string; title?: string }) {
  return (
    <div className="detail-row">
      <dt className="detail-label">{label}</dt>
      <dd className="detail-value" title={title}>
        {value}
      </dd>
    </div>
  );
}

/**
 * The signed-in account summary. Uses the session user, so the email and role
 * always match what the server reports.
 */
export function AccountCard({ showLastLogin = false }: { showLastLogin?: boolean }) {
  const { user } = useAuth();
  if (!user) return null;

  return (
    <section className="card self-start">
      <div className="card-head">
        <h2 className="text-base font-semibold text-ink-900">Account</h2>
        <StatusBadge tone="green">Active</StatusBadge>
      </div>
      <div className="card-body pt-1">
        <dl>
          <Row label="Email" value={user.email} title={user.email} />
          <Row label="Role" value={roleLabel(user.role)} />
          <Row label="Created" value={formatDate(user.created_at)} />
          {showLastLogin ? (
            <Row label="Last login" value={formatDateTime(user.last_login_at)} />
          ) : null}
        </dl>
      </div>
    </section>
  );
}
