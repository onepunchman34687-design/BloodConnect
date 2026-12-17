import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { ProgressBar } from '../components/ProgressBar';
import { Skeleton } from '../components/Skeleton';
import { StatCard } from '../components/StatCard';
import { StatusBadge } from '../components/StatusBadge';
import {
  availabilityLabel,
  availabilityTone,
  formatDateTime,
  formatShortDateTime,
  humanComponent,
  responseLabel,
  responseTone,
  statusLabel,
  statusTone,
} from '../lib/format';
import type { RequestDetail } from '../lib/types';

const EVENT_LABEL: Record<string, string> = {
  request_created: 'Request created',
  round_started: 'Round started',
  round_ended: 'Round ended',
  waves_resumed: 'Next wave resumed',
  wave_sent: 'Donor wave sent',
  status_changed: 'Status changed',
  donor_accepted: 'Donor accepted',
  donor_declined: 'Donor declined',
  donor_withdrew: 'Donor withdrew',
  donor_contacted: 'Contact opened',
  donor_did_not_arrive: 'Donor did not arrive',
  donation_outcome: 'Donation outcome recorded',
  matching_blocked: 'Automatic matching blocked',
};

function eventLabel(eventType: string): string {
  return EVENT_LABEL[eventType] ?? eventType.replaceAll('_', ' ');
}

export function HospitalRequestPage() {
  const { id = '' } = useParams();
  const [data, setData] = useState<RequestDetail | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [cancelReason, setCancelReason] = useState('');
  const [target, setTarget] = useState('');

  const load = useCallback(async () => {
    try {
      const response = await api.get<RequestDetail>(`/api/hospital/requests/${id}`);
      setData(response.data);
      setTarget(String(response.data.request.acceptance_target));
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function run(label: string, action: () => Promise<void>) {
    setBusy(label);
    setError('');
    setNotice('');
    try {
      await action();
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy('');
    }
  }

  if (!data) {
    return (
      <Layout>
        <PageHeader eyebrow="Hospital · Request" title="Request" subtitle="Loading the request." />
        {error ? (
          <div className="mt-6">
            <Alert tone="error">{error}</Alert>
          </div>
        ) : null}
        {error ? (
          <div className="mt-6">
            <Link className="btn-outline" to="/hospital">
              Back to hospital
            </Link>
          </div>
        ) : (
          <div className="mt-7 space-y-5">
            <Skeleton lines={4} />
            <Skeleton lines={4} />
          </div>
        )}
      </Layout>
    );
  }

  const { request, donors, rounds, events, can_start_round } = data;
  const progress = request.progress;
  const closed = progress.is_final;

  return (
    <Layout>
      <PageHeader
        eyebrow="Hospital · Request"
        title={request.patient_reference}
        subtitle={`${request.blood_group} · ${humanComponent(request.component)} · needed by ${formatDateTime(
          request.required_by,
        )}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {request.availability ? (
              <StatusBadge tone={availabilityTone(request.availability.status)}>
                {availabilityLabel(request.availability)}
              </StatusBadge>
            ) : null}
            <StatusBadge tone={statusTone(request.status)}>
              {statusLabel(request.status)}
            </StatusBadge>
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

      <div className="mt-7 grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Progress</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  {progress.accepted} of {progress.target} accepted · wave{' '}
                  {progress.wave_number} · radius {progress.radius_km} km
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {can_start_round ? (
                  <button
                    type="button"
                    className="btn-primary px-3 text-sm"
                    disabled={busy !== ''}
                    onClick={() =>
                      run('round', async () => {
                        await api.post(`/api/hospital/requests/${request.id}/rounds`);
                        setNotice('Round started. The scheduler will send the first wave.');
                      })
                    }
                  >
                    Start round
                  </button>
                ) : null}
                {request.status === 'ACCEPTED' ? (
                  <button
                    type="button"
                    className="btn-primary px-3 text-sm"
                    disabled={busy !== ''}
                    onClick={() =>
                      run('fulfil', async () => {
                        await api.post(`/api/hospital/requests/${request.id}/fulfil`);
                        setNotice('Request marked fulfilled.');
                      })
                    }
                  >
                    Mark fulfilled
                  </button>
                ) : null}
              </div>
            </div>
            <div className="card-body space-y-4">
              <ProgressBar accepted={progress.accepted} target={progress.target} />
              <div className="grid grid-cols-2 gap-3">
                <StatCard
                  label="Round started"
                  value={formatShortDateTime(request.round_started_at)}
                  tone="brand"
                />
                <StatCard
                  label="Round deadline"
                  value={formatShortDateTime(request.round_deadline_at)}
                  tone="amber"
                />
                <StatCard label="Wave" value={String(request.current_wave_number)} />
                <StatCard label="Radius" value={`${request.current_radius_km} km`} />
              </div>

              {request.requisition_name ? (
                <a
                  className="btn-outline w-fit px-3 text-sm"
                  href={`/api/hospital/requests/${request.id}/requisition`}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open requisition slip
                </a>
              ) : null}

              {!closed && request.current_wave_number === 0 ? (
                <div className="flex flex-wrap items-end gap-3 border-t border-slate-100 pt-4">
                  <div>
                    <label className="label" htmlFor="target">
                      Acceptance target
                    </label>
                    <input
                      id="target"
                      className="input w-32"
                      inputMode="numeric"
                      value={target}
                      onChange={(e) => setTarget(e.target.value)}
                    />
                  </div>
                  <button
                    type="button"
                    className="btn-outline"
                    disabled={busy !== ''}
                    onClick={() =>
                      run('target', async () => {
                        await api.post(`/api/hospital/requests/${request.id}/target`, {
                          acceptance_target: Number(target),
                        });
                        setNotice('Target updated.');
                      })
                    }
                  >
                    Save target
                  </button>
                  <p className="hint w-full">The target can change only before the first wave.</p>
                </div>
              ) : null}

              {!closed ? (
                <div className="flex flex-wrap items-end gap-3 border-t border-slate-100 pt-4">
                  <div className="min-w-[220px] flex-1">
                    <label className="label" htmlFor="cancel_reason">
                      Cancel this request
                    </label>
                    <input
                      id="cancel_reason"
                      className="input"
                      placeholder="Short reason"
                      value={cancelReason}
                      onChange={(e) => setCancelReason(e.target.value)}
                    />
                  </div>
                  <button
                    type="button"
                    className="btn-outline"
                    disabled={busy !== '' || cancelReason.trim().length < 3}
                    onClick={() =>
                      run('cancel', async () => {
                        await api.post(`/api/hospital/requests/${request.id}/cancel`, {
                          reason: cancelReason,
                        });
                        setCancelReason('');
                        setNotice('Request cancelled. Alerted donors were told.');
                      })
                    }
                  >
                    Cancel request
                  </button>
                </div>
              ) : request.cancellation_reason ? (
                <Alert tone="warn">Cancelled: {request.cancellation_reason}</Alert>
              ) : null}
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Accepting donors</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Contact details appear only after a donor accepts.
                </p>
              </div>
            </div>
            <div className="card-body">
              {donors.length === 0 ? (
                <EmptyState
                  icon="drop"
                  title="No donor has accepted yet"
                  hint="Automatic alerts go out in waves while the round is running."
                />
              ) : (
                <ul className="space-y-3">
                  {donors.map((donor) => {
                    const canReveal = donor.state === 'ACCEPTED';
                    const canOutcome = ['ACCEPTED', 'CONTACTED', 'ARRIVAL_CONFIRMED'].includes(
                      donor.state,
                    );
                    return (
                      <li key={donor.donor_id} className="rounded-xl border border-slate-200 p-4">
                        <div className="flex flex-wrap items-center gap-2">
                          <StatusBadge tone={responseTone(donor.state)}>
                            {responseLabel(donor.state)}
                          </StatusBadge>
                          <span className="text-xs text-ink-500">
                            Responded {formatDateTime(donor.responded_at)}
                          </span>
                        </div>
                        <p className="mt-2 text-sm text-ink-900">
                          {donor.full_name ?? 'Name hidden until you open the contact'}
                          {donor.phone ? ` · ${donor.phone}` : ''}
                        </p>
                        <div className="mt-3 flex flex-wrap gap-2">
                          {canReveal ? (
                            <button
                              type="button"
                              className="btn-outline px-3 text-sm"
                              disabled={busy !== '' || closed}
                              onClick={() =>
                                run('reveal', async () => {
                                  const response = await api.post<{
                                    donor: { full_name: string | null; phone: string | null };
                                  }>(
                                    `/api/hospital/requests/${request.id}/donors/${donor.donor_id}/contact`,
                                  );
                                  setNotice(
                                    `Contact opened for ${response.data.donor.full_name ?? 'the donor'}.`,
                                  );
                                })
                              }
                            >
                              Open contact
                            </button>
                          ) : null}
                          {canOutcome ? (
                            <>
                              <button
                                type="button"
                                className="btn-outline px-3 text-sm"
                                disabled={busy !== ''}
                                onClick={() =>
                                  run('arrived', async () => {
                                    await api.post(
                                      `/api/hospital/requests/${request.id}/donors/${donor.donor_id}/outcome`,
                                      { outcome: 'ARRIVED' },
                                    );
                                    setNotice('Arrival confirmed.');
                                  })
                                }
                              >
                                Arrived
                              </button>
                              <button
                                type="button"
                                className="btn-outline px-3 text-sm"
                                disabled={busy !== ''}
                                onClick={() =>
                                  run('completed', async () => {
                                    await api.post(
                                      `/api/hospital/requests/${request.id}/donors/${donor.donor_id}/outcome`,
                                      { outcome: 'COMPLETED' },
                                    );
                                    setNotice('Donation completed.');
                                  })
                                }
                              >
                                Donation completed
                              </button>
                              <button
                                type="button"
                                className="btn-outline px-3 text-sm"
                                disabled={busy !== ''}
                                onClick={() =>
                                  run('not-completed', async () => {
                                    await api.post(
                                      `/api/hospital/requests/${request.id}/donors/${donor.donor_id}/outcome`,
                                      { outcome: 'NOT_COMPLETED' },
                                    );
                                    setNotice('Outcome recorded.');
                                  })
                                }
                              >
                                Not completed
                              </button>
                            </>
                          ) : null}
                          {donor.state === 'ACCEPTED' || donor.state === 'CONTACTED' ? (
                            <button
                              type="button"
                              className="btn-ghost px-3 text-sm"
                              disabled={busy !== ''}
                              onClick={() =>
                                run('no-show', async () => {
                                  await api.post(
                                    `/api/hospital/requests/${request.id}/donors/${donor.donor_id}/did-not-arrive`,
                                  );
                                  setNotice('Marked as did not arrive.');
                                })
                              }
                            >
                              Did not arrive
                            </button>
                          ) : null}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Timeline</h2>
                <p className="mt-0.5 text-sm text-ink-500">Newest first</p>
              </div>
            </div>
            <div className="card-body">
              {events.length === 0 ? (
                <p className="text-sm text-ink-500">No event yet.</p>
              ) : (
                <ul className="space-y-3 border-l border-slate-200 pl-4">
                  {events.map((event, index) => (
                    <li key={`${event.event_type}-${index}`} className="relative text-sm">
                      <span
                        className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-brand-400 ring-2 ring-white"
                        aria-hidden="true"
                      />
                      <span className="font-medium text-ink-900">
                        {eventLabel(event.event_type)}
                      </span>
                      {event.new_status ? (
                        <span className="text-ink-500"> → {event.new_status}</span>
                      ) : null}
                      <span className="block text-xs text-ink-400">
                        {formatDateTime(event.created_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>
        </div>

        <div className="space-y-5 self-start">
          <section className="card">
            <div className="card-head">
              <h2 className="text-base font-semibold text-ink-900">Rounds</h2>
            </div>
            <div className="card-body">
              {rounds.length === 0 ? (
                <p className="text-sm text-ink-500">No round started.</p>
              ) : (
                <ul className="space-y-3">
                  {rounds.map((round) => (
                    <li key={round.id} className="text-sm">
                      <p className="font-medium text-ink-900">
                        Round {round.round_number} · {round.status}
                      </p>
                      <p className="text-xs text-ink-500">
                        Started {formatDateTime(round.started_at)}
                      </p>
                      <p className="text-xs text-ink-500">
                        Deadline {formatDateTime(round.deadline_at)}
                        {round.end_reason ? ` · ended: ${round.end_reason}` : ''}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="card">
            <div className="card-body space-y-3">
              <Link className="btn-outline btn-block" to="/hospital">
                Back to hospital
              </Link>
              <p className="text-xs leading-relaxed text-ink-500">
                BloodConnect never confirms that a donation will happen. Your blood bank screens
                every donor.
              </p>
            </div>
          </section>
        </div>
      </div>
    </Layout>
  );
}
