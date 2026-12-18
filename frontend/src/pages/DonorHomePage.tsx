import { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { NotificationsPanel } from '../components/NotificationsPanel';
import { ProgressBar } from '../components/ProgressBar';
import { Skeleton } from '../components/Skeleton';
import { StatCard } from '../components/StatCard';
import { PageHeader } from '../components/PageHeader';
import { StatusBadge } from '../components/StatusBadge';
import {
  formatDate,
  formatDateTime,
  humanComponent,
  responseLabel,
  responseTone,
  statusLabel,
  statusTone,
  visitLabel,
  visitTone,
} from '../lib/format';
import { downloadVisitCalendar } from '../lib/calendar';
import {
  currentPushSubscription,
  disablePushAlerts,
  enablePushAlerts,
  notificationPermission,
  pushSupported,
} from '../lib/push';
import {
  BLOOD_GROUPS,
  type Consent,
  type DonationVisit,
  type DonorHospital,
  type DonorProfile,
  type DonorRequest,
  type DonationRecord,
  type DonationRecordStats,
  type QueueStatus,
} from '../lib/types';

function queueStatusText(queue: QueueStatus): string {
  const status = (queue.status ?? '').toLowerCase();
  const labels: Record<string, string> = {
    active: 'Waiting',
    called: 'Now called',
    completed: 'Completed',
    skipped: 'Skipped',
    cancelled: 'Cancelled',
  };
  const parts = [labels[status] ?? (queue.status ?? '')];
  if (queue.queue_position != null) parts.push(`Position ${queue.queue_position}`);
  return parts.filter(Boolean).join(' · ');
}

type PushState = 'unknown' | 'on' | 'off' | 'blocked' | 'unsupported';

type ProfileForm = {
  full_name: string;
  phone: string;
  blood_group: string;
  date_of_birth: string;
  location_label: string;
  latitude: string;
  longitude: string;
};

function formFrom(profile: DonorProfile | null): ProfileForm {
  return {
    full_name: profile?.full_name ?? '',
    phone: profile?.phone ?? '',
    blood_group: profile?.blood_group ?? '',
    date_of_birth: profile?.date_of_birth ?? '',
    location_label: profile?.location_label ?? '',
    latitude: profile?.latitude != null ? String(profile.latitude) : '',
    longitude: profile?.longitude != null ? String(profile.longitude) : '',
  };
}

function RequestCard({
  request,
  children,
}: {
  request: DonorRequest;
  children?: React.ReactNode;
}) {
  return (
    <li className="rounded-xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-lg bg-brand-50 px-2 py-1 text-sm font-semibold text-brand-800">
          {request.blood_group}
        </span>
        <span className="text-sm font-medium text-ink-900">
          {humanComponent(request.component)}
        </span>
        <StatusBadge tone={statusTone(request.status)}>{statusLabel(request.status)}</StatusBadge>
        <StatusBadge tone={responseTone(request.response_state)}>
          {responseLabel(request.response_state)}
        </StatusBadge>
        {request.urgency === 'URGENT' || request.urgency === 'CRITICAL' ? (
          <StatusBadge tone="amber">{request.urgency === 'CRITICAL' ? 'Critical' : 'Urgent'}</StatusBadge>
        ) : null}
      </div>

      <p className="mt-2 text-sm text-ink-700">
        {request.hospital?.name ?? 'Hospital'}
        {request.hospital?.address ? `, ${request.hospital.address}` : ''}
      </p>
      <p className="mt-1 text-xs text-ink-500">
        Needed by {formatDateTime(request.required_by)} · {request.units_required} unit
        {request.units_required === 1 ? '' : 's'} · {request.progress?.accepted ?? 0} of{' '}
        {request.acceptance_target} accepted
      </p>
      <div className="mt-2">
        <ProgressBar
          accepted={request.progress?.accepted ?? 0}
          target={request.acceptance_target}
        />
      </div>
      {request.hospital?.arrival_instructions ? (
        <p className="mt-2 rounded-lg bg-slate-50 p-2.5 text-xs leading-relaxed text-ink-600">
          {request.hospital.arrival_instructions}
        </p>
      ) : null}
      {request.hospital?.phone ? (
        <p className="mt-1 text-xs text-ink-500">Hospital phone: {request.hospital.phone}</p>
      ) : null}
      {children ? <div className="mt-3 flex flex-wrap gap-2">{children}</div> : null}
    </li>
  );
}

export function DonorHomePage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [profile, setProfile] = useState<DonorProfile | null>(null);
  const [consent, setConsent] = useState<Consent | null>(null);
  const [form, setForm] = useState<ProfileForm>(formFrom(null));
  const [lastDonation, setLastDonation] = useState('');
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [incoming, setIncoming] = useState<DonorRequest[]>([]);
  const [history, setHistory] = useState<DonorRequest[]>([]);
  const [hospitals, setHospitals] = useState<DonorHospital[]>([]);
  const [visits, setVisits] = useState<DonationVisit[]>([]);
  const [queueInfo, setQueueInfo] = useState<Record<string, QueueStatus>>({});
  const [donationRecords, setDonationRecords] = useState<DonationRecord[]>([]);
  const [donationStats, setDonationStats] = useState<DonationRecordStats | null>(null);
  const [recordForm, setRecordForm] = useState({
    donated_on: '',
    component: 'WHOLE_BLOOD',
    hospital_name: '',
    notes: '',
  });
  const [editingRecordId, setEditingRecordId] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState(
    () => (location.state as { notice?: string } | null)?.notice ?? '',
  );
  const [busy, setBusy] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [pushState, setPushState] = useState<PushState>('unknown');

  const consentGranted = consent?.status === 'GRANTED';

  const load = useCallback(async () => {
    try {
      const [profileResponse, requestsResponse, hospitalsResponse, visitsResponse, recordsResponse] =
        await Promise.all([
          api.get<{ profile: DonorProfile; consent: Consent }>('/api/donor/profile'),
          api.get<{ incoming: DonorRequest[]; history: DonorRequest[] }>('/api/donor/requests'),
          api.get<{ hospitals: DonorHospital[] }>('/api/donor/hospitals'),
          api.get<{ visits: DonationVisit[] }>('/api/donor/visits'),
          api.get<{ records: DonationRecord[]; stats: DonationRecordStats }>('/api/donor/donation-records'),
        ]);
      setProfile(profileResponse.data.profile);
      setConsent(profileResponse.data.consent);
      setForm(formFrom(profileResponse.data.profile));
      setLastDonation(profileResponse.data.profile.last_donation_date ?? '');
      setIncoming(requestsResponse.data.incoming);
      setHistory(requestsResponse.data.history);
      setHospitals(hospitalsResponse.data.hospitals);
      setVisits(visitsResponse.data.visits);
      void Promise.all(
        visitsResponse.data.visits
          .filter(
            (visit) =>
              visit.queue_token &&
              (visit.status === 'REQUESTED' || visit.status === 'SCHEDULED'),
          )
          .map(async (visit) => {
            try {
              const response = await api.get<{ queue: QueueStatus | null }>(
                `/api/donor/visits/${visit.id}/queue`,
              );
              return [visit.id, response.data.queue] as const;
            } catch {
              return [visit.id, null] as const;
            }
          }),
      ).then((entries) => {
        const next: Record<string, QueueStatus> = {};
        for (const [id, queue] of entries) {
          if (queue) next[id] = queue;
        }
        setQueueInfo(next);
      });
      setDonationRecords(recordsResponse.data.records);
      setDonationStats(recordsResponse.data.stats);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const state = location.state as { notice?: string } | null;
    if (state?.notice) {
      navigate(location.pathname, { replace: true, state: null });
    }
  }, [location.pathname, location.state, navigate]);

  useEffect(() => {
    if (!pushSupported()) {
      setPushState('unsupported');
      return;
    }
    if (notificationPermission() === 'denied') {
      setPushState('blocked');
      return;
    }
    void currentPushSubscription()
      .then((subscription) => setPushState(subscription ? 'on' : 'off'))
      .catch(() => setPushState('off'));
  }, []);

  useEffect(() => {
    if (!('serviceWorker' in navigator)) return undefined;
    const onMessage = (event: MessageEvent) => {
      const data = event.data as { type?: string; title?: string } | undefined;
      if (data?.type === 'bc-push') {
        setNotice(`Browser alert arrived: ${data.title ?? 'Blood donors needed nearby'}.`);
      }
    };
    navigator.serviceWorker.addEventListener('message', onMessage);
    return () => navigator.serviceWorker.removeEventListener('message', onMessage);
  }, []);

  const activeBadge = useMemo(() => {
    if (!profile) return <StatusBadge tone="slate">Loading</StatusBadge>;
    if (profile.alerts_enabled && profile.is_available && consentGranted) {
      return <StatusBadge tone="green">Alerts on</StatusBadge>;
    }
    if (!consentGranted) return <StatusBadge tone="amber">Consent needed</StatusBadge>;
    return <StatusBadge tone="amber">Alerts off</StatusBadge>;
  }, [profile, consentGranted]);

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

  function saveProfile(event: React.FormEvent) {
    event.preventDefault();
    void run('profile', async () => {
      const response = await api.put<{ profile: DonorProfile; consent: Consent }>(
        '/api/donor/profile',
        {
          full_name: form.full_name,
          phone: form.phone,
          blood_group: form.blood_group,
          date_of_birth: form.date_of_birth,
          latitude: Number(form.latitude),
          longitude: Number(form.longitude),
          location_label: form.location_label,
        },
      );
      setProfile(response.data.profile);
      setConsent(response.data.consent);
      setNotice('Profile saved. Your location is stored rounded to about 1 km.');
    });
  }

  function grantConsent() {
    if (!consent) return;
    void run('consent', async () => {
      const response = await api.post<{ profile: DonorProfile; consent: Consent }>(
        '/api/donor/consent',
        { accepted: true, version: consent.current_version },
      );
      setProfile(response.data.profile);
      setConsent(response.data.consent);
      setNotice('Consent recorded.');
    });
  }

  function withdrawConsent() {
    void run('withdraw-consent', async () => {
      const response = await api.post<{ profile: DonorProfile; consent: Consent }>(
        '/api/donor/consent/withdraw',
      );
      setProfile(response.data.profile);
      setConsent(response.data.consent);
      setNotice('Consent withdrawn. Alerts stopped.');
    });
  }

  function setAlerts(enabled: boolean) {
    void run('alerts', async () => {
      const response = await api.patch<{ profile: DonorProfile }>('/api/donor/alerts', {
        alerts_enabled: enabled,
      });
      setProfile(response.data.profile);
      setNotice(enabled ? 'Alerts turned on.' : 'Alerts turned off.');
    });
  }

  function setAvailability(available: boolean) {
    void run('availability', async () => {
      const response = await api.patch<{ profile: DonorProfile }>('/api/donor/availability', {
        is_available: available,
      });
      setProfile(response.data.profile);
      setNotice(available ? 'You are marked available.' : 'You are marked not available.');
    });
  }

  function saveHistory(event: React.FormEvent) {
    event.preventDefault();
    void run('history', async () => {
      const response = await api.put<{ profile: DonorProfile }>('/api/donor/donation-history', {
        last_donation_date: lastDonation || null,
      });
      setProfile(response.data.profile);
      setNotice('Donation history saved.');
    });
  }

  function resetRecordForm() {
    setRecordForm({ donated_on: '', component: 'WHOLE_BLOOD', hospital_name: '', notes: '' });
    setEditingRecordId(null);
  }

  function saveDonationRecord(event: React.FormEvent) {
    event.preventDefault();
    void run('donation-record', async () => {
      const payload = {
        donated_on: recordForm.donated_on,
        component: recordForm.component,
        hospital_name: recordForm.hospital_name || null,
        notes: recordForm.notes || null,
      };
      if (editingRecordId) {
        await api.put(`/api/donor/donation-records/${editingRecordId}`, payload);
        setNotice('Donation record updated.');
      } else {
        await api.post('/api/donor/donation-records', payload);
        setNotice('Donation record added.');
      }
      resetRecordForm();
      await load();
    });
  }

  function editDonationRecord(record: DonationRecord) {
    setEditingRecordId(record.id);
    setRecordForm({
      donated_on: record.donated_on ?? '',
      component: record.component,
      hospital_name: record.hospital_name ?? '',
      notes: record.notes ?? '',
    });
  }

  function removeDonationRecord(recordId: string) {
    void run(`remove-${recordId}`, async () => {
      await api.delete(`/api/donor/donation-records/${recordId}`);
      setNotice('Donation record removed.');
      await load();
    });
  }

  function enablePush() {
    void run('push', async () => {
      await enablePushAlerts();
      setPushState('on');
      setNotice('Browser alerts are on for this device.');
    });
  }

  function disablePush() {
    void run('push', async () => {
      await disablePushAlerts();
      setPushState('off');
      setNotice('Browser alerts are off for this device.');
    });
  }

  function cancelVisit(visitId: string) {
    void run(`visit-${visitId}`, async () => {
      const response = await api.post<{ message: string }>(`/api/donor/visits/${visitId}/cancel`);
      setNotice(response.data.message);
      await load();
    });
  }

  function respond(requestId: string, action: 'accept' | 'decline' | 'withdraw') {
    void run(requestId + action, async () => {
      const response = await api.post<{ message: string }>(
        `/api/donor/requests/${requestId}/${action}`,
      );
      setNotice(response.data.message);
      await load();
    });
  }

  if (!loaded) {
    return (
      <Layout>
        <PageHeader
          eyebrow="Donor"
          title="Your donor account"
          subtitle="You decide when a hospital can reach you."
        />
        <div className="mt-7 grid gap-5 lg:grid-cols-3">
          <div className="space-y-5 lg:col-span-2">
            <Skeleton lines={6} />
            <Skeleton lines={3} />
          </div>
          <Skeleton lines={4} />
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <PageHeader
        eyebrow="Donor"
        title="Your donor account"
        subtitle="You decide when a hospital can reach you. A hospital sees your name and phone only after you accept."
        actions={activeBadge}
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
        <StatCard
          label="Alerts"
          value={profile?.alerts_enabled ? 'On' : 'Off'}
          tone={profile?.alerts_enabled ? 'green' : 'amber'}
          hint="You can pause any time"
        />
        <StatCard
          label="Availability"
          value={profile?.is_available ? 'Available' : 'Paused'}
          tone={profile?.is_available ? 'green' : 'slate'}
          hint="Your choice, always"
        />
        <StatCard
          label="Consent"
          value={consentGranted ? 'Granted' : 'Not granted'}
          tone={consentGranted ? 'green' : 'amber'}
          hint="Withdraw when you want"
        />
        <StatCard
          label="Open requests"
          value={String(incoming.length)}
          tone={incoming.length > 0 ? 'brand' : 'slate'}
          hint="Waiting for your answer"
        />
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Donor profile</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  No exact address is stored. Your location is rounded to about 1 km.
                </p>
              </div>
            </div>
            <form className="card-body space-y-4" onSubmit={saveProfile}>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="label" htmlFor="full_name">
                    Full name
                  </label>
                  <input
                    id="full_name"
                    className="input"
                    value={form.full_name}
                    onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="phone">
                    Mobile number
                  </label>
                  <input
                    id="phone"
                    className="input"
                    inputMode="tel"
                    value={form.phone}
                    onChange={(e) => setForm({ ...form, phone: e.target.value })}
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="blood_group">
                    Blood group
                  </label>
                  <select
                    id="blood_group"
                    className="input"
                    value={form.blood_group}
                    onChange={(e) => setForm({ ...form, blood_group: e.target.value })}
                    required
                  >
                    <option value="">Choose</option>
                    {BLOOD_GROUPS.map((group) => (
                      <option key={group} value={group}>
                        {group}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="label" htmlFor="date_of_birth">
                    Date of birth
                  </label>
                  <input
                    id="date_of_birth"
                    type="date"
                    className="input"
                    value={form.date_of_birth}
                    onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })}
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="latitude">
                    Latitude
                  </label>
                  <input
                    id="latitude"
                    className="input"
                    inputMode="decimal"
                    value={form.latitude}
                    onChange={(e) => setForm({ ...form, latitude: e.target.value })}
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="longitude">
                    Longitude
                  </label>
                  <input
                    id="longitude"
                    className="input"
                    inputMode="decimal"
                    value={form.longitude}
                    onChange={(e) => setForm({ ...form, longitude: e.target.value })}
                    required
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="label" htmlFor="location_label">
                    Area and city
                  </label>
                  <input
                    id="location_label"
                    className="input"
                    placeholder="For example: Indiranagar, Bengaluru"
                    value={form.location_label}
                    onChange={(e) => setForm({ ...form, location_label: e.target.value })}
                    required
                  />
                </div>
              </div>
              <button type="submit" className="btn-primary" disabled={busy === 'profile'}>
                {busy === 'profile' ? 'Saving…' : 'Save profile'}
              </button>
            </form>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Consent</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Version {consent?.current_version ?? '1.0'} ·{' '}
                  {consentGranted ? 'Granted' : 'Not granted'}
                </p>
              </div>
              {consentGranted ? (
                <button
                  type="button"
                  className="btn-outline px-3 text-sm"
                  onClick={withdrawConsent}
                  disabled={busy === 'withdraw-consent'}
                >
                  Withdraw consent
                </button>
              ) : null}
            </div>
            <div className="card-body space-y-4">
              <ul className="space-y-2 text-sm leading-relaxed text-ink-600">
                {(consent?.terms ?? []).map((term) => (
                  <li key={term}>{term}</li>
                ))}
              </ul>

              {consentGranted ? (
                <p className="text-sm text-emerald-700">
                  Consent recorded on {formatDateTime(consent?.consent_at ?? null)}.
                </p>
              ) : (
                <>
                  <label className="flex items-start gap-2 text-sm text-ink-700">
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={acceptedTerms}
                      onChange={(e) => setAcceptedTerms(e.target.checked)}
                    />
                    I accept these terms.
                  </label>
                  {consent?.missing_fields.length ? (
                    <Alert tone="warn">
                      Complete your profile first: {consent.missing_fields.join(', ')}.
                    </Alert>
                  ) : null}
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={grantConsent}
                    disabled={!acceptedTerms || busy === 'consent'}
                  >
                    {busy === 'consent' ? 'Recording…' : 'Accept and record consent'}
                  </button>
                </>
              )}
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Reachability</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Alerts need consent, a complete profile and alerts switched on.
                </p>
              </div>
            </div>
            <div className="card-body space-y-3">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <p className="text-sm font-medium text-ink-900">Donor alerts</p>
                  <p className="text-xs text-ink-500">May we send you an alert?</p>
                </div>
                <button
                  type="button"
                  className={profile?.alerts_enabled ? 'btn-outline' : 'btn-primary'}
                  onClick={() => setAlerts(!profile?.alerts_enabled)}
                  disabled={!consentGranted || busy === 'alerts'}
                >
                  {profile?.alerts_enabled ? 'Turn off' : 'Turn on'}
                </button>
              </div>
              <div className="flex items-center justify-between gap-4 border-t border-slate-100 pt-3">
                <div>
                  <p className="text-sm font-medium text-ink-900">Available to donate</p>
                  <p className="text-xs text-ink-500">You can pause this at any time.</p>
                </div>
                <button
                  type="button"
                  className={profile?.is_available ? 'btn-outline' : 'btn-primary'}
                  onClick={() => setAvailability(!profile?.is_available)}
                  disabled={!consentGranted || busy === 'availability'}
                >
                  {profile?.is_available ? 'Pause' : 'Set available'}
                </button>
              </div>
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">
                  Hospitals where you can donate
                </h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  {hospitals.length} verified hospitals, nearest first. Check the donation time before you go.
                </p>
              </div>
            </div>
            <div className="card-body space-y-3">
              {hospitals.length === 0 ? (
                <EmptyState
                  icon="building"
                  title="No hospital is verified yet"
                  hint="A hospital appears here after an administrator verifies it."
                />
              ) : (
                <ul className="space-y-2 sm:max-h-[520px] sm:overflow-y-auto sm:pr-1">
                  {hospitals.map((row, index) => (
                    <li
                      key={row.id}
                      className="hover-lift animate-fade-up rounded-xl border border-slate-200 p-3"
                      style={{ animationDelay: `${Math.min(index, 8) * 35}ms` }}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p className="text-sm font-semibold text-ink-900">{row.name}</p>
                            {row.is_nearby ? <StatusBadge tone="green">Nearby</StatusBadge> : null}
                          </div>
                          <p className="text-xs text-ink-500">
                            {row.address}
                            {row.distance_km != null ? ` · ${row.distance_km} km away` : ''}
                          </p>
                          {row.blood_bank_floor || row.blood_bank_room || row.blood_bank_bed ? (
                            <p className="mt-1 text-xs text-ink-600">
                              {[row.blood_bank_floor, row.blood_bank_room, row.blood_bank_bed]
                                .filter(Boolean)
                                .join(' · ')}
                            </p>
                          ) : null}
                          <p className="mt-1 text-xs text-ink-600">
                            {row.donation_open_time && row.donation_close_time
                              ? `Donation time: ${row.donation_days || 'Open'} ${row.donation_open_time}–${row.donation_close_time}`
                              : row.donation_days
                                ? `Donation days: ${row.donation_days}. Call the hospital for the time.`
                                : 'Call the hospital for the donation time.'}
                          </p>
                          {row.open_visit ? (
                            <p className="mt-1 text-xs text-emerald-700">
                              You asked this hospital.{' '}
                              {row.open_visit.scheduled_at
                                ? ` Time: ${formatDateTime(row.open_visit.scheduled_at)}.`
                                : ' Waiting for a time.'}
                            </p>
                          ) : null}
                        </div>
                        {row.open_visit ? (
                          <StatusBadge tone={visitTone(row.open_visit.status)}>
                            {visitLabel(row.open_visit.status)}
                          </StatusBadge>
                        ) : (
                          <button
                            type="button"
                            className="btn-outline px-3 text-sm"
                            onClick={() => navigate(`/donor/ask/${row.id}`)}
                          >
                            Ask to donate
                          </button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
              <p className="hint">
                Pick a hospital to enter your details and schedule your donation appointment.
              </p>
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Your donation visits</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Appointments you booked or your hospital set for you.
                </p>
              </div>
            </div>
            <div className="card-body">
              {visits.length === 0 ? (
                <EmptyState
                  icon="consent"
                  title="No visit yet"
                  hint="Choose a hospital above and select Ask to donate to schedule an appointment."
                />
              ) : (
                <ul className="space-y-3">
                  {visits.map((visit) => (
                    <li key={visit.id} className="rounded-xl border border-slate-200 p-4">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-ink-900">
                          {visit.hospital.name}
                        </span>
                        <StatusBadge tone={visitTone(visit.status)}>
                          {visitLabel(visit.status)}
                        </StatusBadge>
                      </div>
                      <p className="mt-1 text-xs text-ink-500">
                        {visit.scheduled_at
                          ? `${formatDateTime(visit.scheduled_at)} · ${visit.place ?? ''}`
                          : `Asked ${formatDateTime(visit.requested_at)}. Waiting for the hospital.`}
                      </p>
                      {visit.queue_token ? (
                        <p className="mt-1 text-xs font-medium text-emerald-700">
                          Queue token {visit.queue_token} · show this at the blood bank
                          {queueInfo[visit.id] && queueStatusText(queueInfo[visit.id])
                            ? ` · ${queueStatusText(queueInfo[visit.id])}`
                            : ''}
                        </p>
                      ) : null}
                      {visit.scheduled_at ||
                      visit.status === 'REQUESTED' ||
                      visit.status === 'SCHEDULED' ? (
                        <div className="mt-2 flex flex-wrap gap-2">
                          {visit.scheduled_at ? (
                            <button
                              type="button"
                              className="btn-outline px-3 text-sm"
                              onClick={() => downloadVisitCalendar(visit)}
                            >
                              Add to calendar
                            </button>
                          ) : null}
                          {visit.status === 'REQUESTED' || visit.status === 'SCHEDULED' ? (
                            <button
                              type="button"
                              className="btn-ghost px-3 text-sm"
                              disabled={busy === `visit-${visit.id}`}
                              onClick={() => cancelVisit(visit.id)}
                            >
                              Cancel visit
                            </button>
                          ) : null}
                        </div>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Browser alerts</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  A short alert on this device when a hospital needs donors. It works when the tab
                  is closed.
                </p>
              </div>
              {pushState === 'on' ? <StatusBadge tone="green">On</StatusBadge> : null}
            </div>
            <div className="card-body space-y-3">
              {pushState === 'unsupported' ? (
                <p className="text-sm text-ink-600">
                  This browser cannot show browser alerts. The in-app inbox still works.
                </p>
              ) : pushState === 'blocked' ? (
                <Alert tone="warn">
                  Notifications are blocked for this site. Allow them in your browser settings,
                  then reload this page.
                </Alert>
              ) : pushState === 'unknown' ? (
                <p className="text-sm text-ink-500">Checking this browser…</p>
              ) : (
                <>
                  <p className="text-sm leading-relaxed text-ink-600">
                    {pushState === 'on'
                      ? 'This device gets an alert when a hospital nearby asks for your blood group.'
                      : 'Turn on an alert for this device, so a nearby request reaches you at once.'}
                  </p>
                  <button
                    type="button"
                    className={pushState === 'on' ? 'btn-outline' : 'btn-primary'}
                    onClick={pushState === 'on' ? disablePush : enablePush}
                    disabled={busy === 'push' || (!consentGranted && pushState !== 'on')}
                  >
                    {busy === 'push'
                      ? 'Working…'
                      : pushState === 'on'
                        ? 'Turn off browser alerts'
                        : 'Turn on browser alerts'}
                  </button>
                  {!consentGranted && pushState !== 'on' ? (
                    <p className="hint">Accept the consent terms first.</p>
                  ) : null}
                </>
              )}
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Donation history</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Self-reported and hospital-verified records. Unverified records are never shown as confirmed.
                </p>
              </div>
            </div>
            <div className="card-body space-y-4">
              <form className="flex flex-wrap items-end gap-3" onSubmit={saveHistory}>
                <div>
                  <label className="label" htmlFor="last_donation">
                    Last donation date
                  </label>
                  <input
                    id="last_donation"
                    type="date"
                    className="input"
                    value={lastDonation}
                    onChange={(e) => setLastDonation(e.target.value)}
                    max={new Date().toISOString().slice(0, 10)}
                  />
                </div>
                <button type="submit" className="btn-outline" disabled={busy === 'history'}>
                  Save
                </button>
                {profile?.last_donation_date ? (
                  <p className="text-xs text-ink-500">
                    Recorded: {formatDate(profile.last_donation_date)} ({profile.donation_source})
                  </p>
                ) : null}
              </form>

              {donationStats ? (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <StatCard label="Records" value={String(donationStats.total)} />
                  <StatCard label="Verified" value={String(donationStats.verified)} tone="green" />
                  <StatCard label="Self-reported" value={String(donationStats.self_reported)} />
                  <StatCard
                    label="Most recent"
                    value={donationStats.most_recent ? formatDate(donationStats.most_recent) : '—'}
                  />
                </div>
              ) : null}

              <form className="space-y-3 rounded-xl border border-slate-200 p-4" onSubmit={saveDonationRecord}>
                <p className="text-sm font-medium text-ink-900">
                  {editingRecordId ? 'Edit donation record' : 'Add a donation record'}
                </p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="label" htmlFor="record_date">Donation date</label>
                    <input
                      id="record_date"
                      type="date"
                      className="input"
                      value={recordForm.donated_on}
                      onChange={(e) => setRecordForm({ ...recordForm, donated_on: e.target.value })}
                      max={new Date().toISOString().slice(0, 10)}
                      required
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="record_component">Component</label>
                    <select
                      id="record_component"
                      className="input"
                      value={recordForm.component}
                      onChange={(e) => setRecordForm({ ...recordForm, component: e.target.value })}
                    >
                      <option value="WHOLE_BLOOD">Whole blood</option>
                      <option value="PACKED_RED_CELLS">Red blood cells</option>
                      <option value="PLATELETS">Platelets</option>
                      <option value="PLASMA">Plasma</option>
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="record_hospital">Hospital or blood bank</label>
                    <input
                      id="record_hospital"
                      className="input"
                      value={recordForm.hospital_name}
                      onChange={(e) => setRecordForm({ ...recordForm, hospital_name: e.target.value })}
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="record_notes">Notes</label>
                    <input
                      id="record_notes"
                      className="input"
                      value={recordForm.notes}
                      onChange={(e) => setRecordForm({ ...recordForm, notes: e.target.value })}
                    />
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="submit" className="btn-primary" disabled={busy === 'donation-record'}>
                    {busy === 'donation-record' ? 'Saving…' : editingRecordId ? 'Update record' : 'Add record'}
                  </button>
                  {editingRecordId ? (
                    <button type="button" className="btn-outline" onClick={resetRecordForm}>
                      Cancel
                    </button>
                  ) : null}
                </div>
              </form>

              {donationRecords.length === 0 ? (
                <EmptyState icon="drop" title="No donation records yet" hint="Add your first recorded donation above." />
              ) : (
                <ul className="space-y-3">
                  {donationRecords.map((record) => (
                    <li key={record.id} className="rounded-xl border border-slate-200 p-4">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-ink-900">
                          {formatDate(record.donated_on)}
                        </span>
                        <StatusBadge tone={record.verified ? 'green' : 'slate'}>
                          {record.verified ? 'Hospital-verified' : 'Self-reported'}
                        </StatusBadge>
                        <span className="text-sm text-ink-600">{record.component.replace(/_/g, ' ')}</span>
                      </div>
                      {record.hospital_name ? (
                        <p className="mt-1 text-xs text-ink-500">{record.hospital_name}</p>
                      ) : null}
                      {record.notes ? <p className="mt-1 text-xs text-ink-500">{record.notes}</p> : null}
                      {!record.verified ? (
                        <div className="mt-2 flex gap-2">
                          <button
                            type="button"
                            className="btn-ghost px-3 text-sm"
                            onClick={() => editDonationRecord(record)}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="btn-ghost px-3 text-sm"
                            onClick={() => removeDonationRecord(record.id)}
                          >
                            Remove
                          </button>
                        </div>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}

              {donationStats?.milestones?.length ? (
                <div>
                  <p className="eyebrow">Milestones</p>
                  <ul className="mt-2 grid gap-2 sm:grid-cols-2">
                    {donationStats.milestones.map((milestone) => (
                      <li
                        key={milestone.code}
                        className={`rounded-xl border p-3 text-sm ${
                          milestone.achieved ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-slate-200 text-ink-500'
                        }`}
                      >
                        {milestone.label} {milestone.achieved ? '✓' : ''}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Requests for you</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  {incoming.length} open · {history.length} in history
                </p>
              </div>
            </div>
            <div className="card-body space-y-5">
              {incoming.length === 0 ? (
                <EmptyState
                  icon="drop"
                  title="No open request needs you right now"
                  hint="When a verified hospital nearby needs your blood group, a short alert appears here."
                />
              ) : (
                <ul className="space-y-3">
                  {incoming.map((request) => (
                    <RequestCard key={request.id} request={request}>
                      {request.can_respond ? (
                        <>
                          <button
                            type="button"
                            className="btn-primary"
                            onClick={() => respond(request.id, 'accept')}
                            disabled={busy !== ''}
                          >
                            Accept
                          </button>
                          <button
                            type="button"
                            className="btn-outline"
                            onClick={() => respond(request.id, 'decline')}
                            disabled={busy !== ''}
                          >
                            Decline
                          </button>
                        </>
                      ) : null}
                    </RequestCard>
                  ))}
                </ul>
              )}

              {history.length > 0 ? (
                <div>
                  <p className="eyebrow">History</p>
                  <ul className="mt-2 space-y-3">
                    {history.map((request) => (
                      <RequestCard key={request.id} request={request}>
                        {request.can_withdraw ? (
                          <button
                            type="button"
                            className="btn-outline"
                            onClick={() => respond(request.id, 'withdraw')}
                            disabled={busy !== ''}
                          >
                            Withdraw acceptance
                          </button>
                        ) : null}
                      </RequestCard>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          </section>
        </div>

        <div className="space-y-5 self-start">
          <NotificationsPanel />
          <section className="card">
            <div className="card-body">
              <p className="eyebrow">Your rights</p>
              <ul className="mt-2 space-y-1.5 text-sm text-ink-600">
                <li>Pause alerts whenever you want.</li>
                <li>Withdraw consent at any time.</li>
                <li>Delete your account.</li>
                <li>Skip any request, with no penalty.</li>
              </ul>
            </div>
          </section>
        </div>
      </div>
    </Layout>
  );
}
