import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { NotificationsPanel } from '../components/NotificationsPanel';
import { PageHeader } from '../components/PageHeader';
import { Skeleton } from '../components/Skeleton';
import { StatCard } from '../components/StatCard';
import { StatusBadge } from '../components/StatusBadge';
import { formatDateTime, humanComponent, statusLabel, statusTone } from '../lib/format';
import type { Hospital } from '../lib/types';

type AdminRequestRow = {
  id: string;
  hospital_name: string | null;
  blood_group: string;
  component: string;
  urgency: string;
  status: string;
  acceptance_target: number;
  accepted: number;
  created_at: string | null;
  required_by: string;
};

type AuditRow = {
  action: string;
  target_type: string | null;
  target_id: string | null;
  detail: Record<string, unknown> | null;
  created_at: string | null;
};

type MatchingState = {
  mode: string;
  rules_active: boolean;
  review_status: string;
  disclaimer: string;
  components_without_rules: string[];
};

const HOSPITAL_TONE: Record<Hospital['status'], 'green' | 'amber' | 'slate'> = {
  APPROVED: 'green',
  PENDING: 'amber',
  SUBMITTED: 'amber',
  UNDER_REVIEW: 'amber',
  REJECTED: 'slate',
  SUSPENDED: 'slate',
};

export function AdminHomePage() {
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [requests, setRequests] = useState<AdminRequestRow[]>([]);
  const [audit, setAudit] = useState<AuditRow[]>([]);
  const [matching, setMatching] = useState<MatchingState | null>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    try {
      const [hospitalsResponse, requestsResponse, auditResponse, matchingResponse] =
        await Promise.all([
          api.get<{ hospitals: Hospital[] }>('/api/admin/hospitals'),
          api.get<{ requests: AdminRequestRow[] }>('/api/admin/requests'),
          api.get<{ audit_logs: AuditRow[] }>('/api/admin/audit-logs'),
          api.get<{ matching: MatchingState }>('/api/admin/matching'),
        ]);
      setHospitals(hospitalsResponse.data.hospitals);
      setRequests(requestsResponse.data.requests);
      setAudit(auditResponse.data.audit_logs);
      setMatching(matchingResponse.data.matching);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function run(label: string, action: () => Promise<void>) {
    setBusy(label);
    setError('');
    setNotice('');
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy('');
    }
  }

  function decide(hospital: Hospital, action: 'approve' | 'reject' | 'suspend') {
    const reason = (reasons[hospital.id] ?? '').trim();
    if (action !== 'approve' && reason.length < 5) {
      setError('Type a reason of at least 5 characters first.');
      return;
    }
    void run(`${action}-${hospital.id}`, async () => {
      await api.post(`/api/admin/hospitals/${hospital.id}/${action}`, reason ? { reason } : {});
      setNotice(`Hospital ${action === 'approve' ? 'approved' : `${action}ed`}.`);
      await load();
    });
  }

  if (!loaded) {
    return (
      <Layout>
        <PageHeader
          eyebrow="Administrator"
          title="Administration"
          subtitle="Hospital review, requests and the audit trail."
        />
        <div className="mt-7 space-y-5">
          <Skeleton lines={6} />
          <Skeleton lines={4} />
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <PageHeader
        eyebrow="Administrator"
        title="Administration"
        subtitle="Verify hospitals, watch requests and read the audit trail. Donor contact details never appear here."
        actions={
          <div className="flex items-center gap-2">
            <Link to="/hospital" className="btn-primary px-3 text-sm">
              Hospital workspace
            </Link>
            <Link to="/admin/community" className="btn-outline px-3 text-sm">
              Community
            </Link>
          </div>
        }
      />

      {error ? (
        <div className="mt-6">
          <Alert tone="error">{error}</Alert>
        </div>
      ) : null}
      {notice ? (
        <div className="mt-6">
          <Alert tone="success">{notice}</Alert>
        </div>
      ) : null}

      <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Hospitals" value={String(hospitals.length)} hint="All accounts" />
        <StatCard
          label="Awaiting review"
          value={String(hospitals.filter((row) => row.status === 'PENDING').length)}
          tone={hospitals.some((row) => row.status === 'PENDING') ? 'amber' : 'green'}
          hint="Needs a decision"
        />
        <StatCard label="Requests" value={String(requests.length)} hint="Recent 200" />
        <StatCard
          label="Matching"
          value={matching?.mode ?? '—'}
          tone={matching?.rules_active ? 'brand' : 'slate'}
          hint={matching?.rules_active ? 'Demo rules only' : 'Automatic alerts off'}
        />
      </div>

      <div className="mt-5 space-y-5">
        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="text-base font-semibold text-ink-900">Hospital review</h2>
              <p className="mt-0.5 text-sm text-ink-500">
                {hospitals.length} hospital{hospitals.length === 1 ? '' : 's'}
              </p>
            </div>
          </div>
          <div className="card-body">
            {hospitals.length === 0 ? (
              <EmptyState
                icon="building"
                title="No hospital has registered yet"
                hint="Hospitals appear here after they sign up and submit a licence."
              />
            ) : (
              <ul className="space-y-4">
                {hospitals.map((hospital) => (
                  <li key={hospital.id} className="rounded-xl border border-slate-200 p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold text-ink-900">
                        {hospital.name ?? 'Unnamed hospital'}
                      </p>
                      <StatusBadge tone={HOSPITAL_TONE[hospital.status]}>
                        {hospital.status}
                      </StatusBadge>
                    </div>
                    <p className="mt-1 text-sm text-ink-600">
                      {hospital.address ?? 'No address'} · {hospital.phone ?? 'No phone'}
                    </p>
                    <p className="text-xs text-ink-500">
                      {hospital.user_email ?? 'No account email'} · submitted{' '}
                      {formatDateTime(hospital.submitted_at)}
                    </p>

                    {(hospital.documents ?? []).length > 0 ? (
                      <ul className="mt-2 space-y-1">
                        {(hospital.documents ?? []).map((doc) => (
                          <li key={doc.id} className="text-xs">
                            <a
                              className="text-brand-700 underline"
                              href={`/api/admin/hospitals/${hospital.id}/documents/${doc.id}`}
                              target="_blank"
                              rel="noreferrer"
                            >
                              {doc.doc_type}: {doc.original_name ?? doc.id}
                            </a>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-2 text-xs text-ink-500">No document uploaded.</p>
                    )}

                    {hospital.rejection_reason ? (
                      <p className="mt-2 text-xs text-ink-500">
                        Last rejection: {hospital.rejection_reason}
                      </p>
                    ) : null}
                    {hospital.suspension_reason ? (
                      <p className="mt-2 text-xs text-ink-500">
                        Suspension: {hospital.suspension_reason}
                      </p>
                    ) : null}

                    <div className="mt-3 flex flex-wrap items-end gap-2">
                      <div className="min-w-[220px] flex-1">
                        <label className="label" htmlFor={`reason-${hospital.id}`}>
                          Reason (needed to reject or suspend)
                        </label>
                        <input
                          id={`reason-${hospital.id}`}
                          className="input"
                          value={reasons[hospital.id] ?? ''}
                          onChange={(e) =>
                            setReasons({ ...reasons, [hospital.id]: e.target.value })
                          }
                        />
                      </div>
                      {hospital.status !== 'APPROVED' ? (
                        <button
                          type="button"
                          className="btn-primary"
                          disabled={busy !== ''}
                          onClick={() => decide(hospital, 'approve')}
                        >
                          Approve
                        </button>
                      ) : null}
                      <button
                        type="button"
                        className="btn-outline"
                        disabled={busy !== ''}
                        onClick={() => decide(hospital, 'reject')}
                      >
                        Reject
                      </button>
                      <button
                        type="button"
                        className="btn-outline"
                        disabled={busy !== ''}
                        onClick={() => decide(hospital, 'suspend')}
                      >
                        Suspend
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="text-base font-semibold text-ink-900">Requests</h2>
              <p className="mt-0.5 text-sm text-ink-500">
                Operational view only. No donor contact details.
              </p>
            </div>
          </div>
          <div className="card-body">
            {requests.length === 0 ? (
              <EmptyState
                icon="info"
                title="No request yet"
                hint="A verified hospital's blood requests appear here."
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {requests.map((row) => (
                  <li key={row.id} className="py-3 first:pt-0 last:pb-0">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-ink-900">
                        {row.hospital_name ?? '—'}
                      </p>
                      <StatusBadge tone={statusTone(row.status)}>
                        {statusLabel(row.status)}
                      </StatusBadge>
                    </div>
                    <p className="mt-1 text-xs text-ink-500">
                      {row.blood_group} · {humanComponent(row.component)} · {row.urgency} ·{' '}
                      {row.accepted} of {row.acceptance_target} accepted
                    </p>
                    <p className="mt-0.5 text-xs text-ink-500">
                      Needed by {formatDateTime(row.required_by)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <div className="grid gap-5 lg:grid-cols-2">
          <section className="card">
            <div className="card-head">
              <h2 className="text-base font-semibold text-ink-900">Matching state</h2>
            </div>
            <div className="card-body space-y-2 text-sm text-ink-600">
              {matching ? (
                <>
                  <p>
                    Mode: <span className="font-medium text-ink-900">{matching.mode}</span>
                  </p>
                  <p>
                    Rules active:{' '}
                    <span className="font-medium text-ink-900">
                      {matching.rules_active ? 'yes' : 'no'}
                    </span>
                  </p>
                  <p>Review status: {matching.review_status}</p>
                  <p>
                    Components without rules:{' '}
                    {matching.components_without_rules.join(', ') || 'none'}
                  </p>
                  <p className="text-xs leading-relaxed text-ink-500">{matching.disclaimer}</p>
                </>
              ) : (
                <p>Loading…</p>
              )}
            </div>
          </section>

          <NotificationsPanel />
        </div>

        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="text-base font-semibold text-ink-900">Audit trail</h2>
              <p className="mt-0.5 text-sm text-ink-500">Newest 100 entries</p>
            </div>
          </div>
          <div className="card-body">
            {audit.length === 0 ? (
              <p className="text-sm text-ink-500">No audit entry yet.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {audit.map((row, index) => (
                  <li key={`${row.action}-${index}`} className="py-2 text-sm">
                    <span className="font-medium text-ink-900">
                      {row.action.replaceAll('_', ' ')}
                    </span>
                    {row.target_type ? (
                      <span className="text-ink-500"> · {row.target_type}</span>
                    ) : null}
                    <span className="text-ink-400"> · {formatDateTime(row.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </Layout>
  );
}
