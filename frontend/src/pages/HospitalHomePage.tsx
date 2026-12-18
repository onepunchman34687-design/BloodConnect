import { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { FileField } from '../components/FileField';
import { Icon } from '../components/Icon';
import { Layout } from '../components/Layout';
import { NotificationsPanel } from '../components/NotificationsPanel';
import { PageHeader } from '../components/PageHeader';
import { ProgressBar } from '../components/ProgressBar';
import { Skeleton } from '../components/Skeleton';
import { StatCard } from '../components/StatCard';
import { StatusBadge } from '../components/StatusBadge';
import {
  availabilityLabel,
  availabilityTone,
  formatDateTime,
  humanComponent,
  statusLabel,
  statusTone,
  toLocalInput,
  toOffsetIso,
  visitLabel,
  visitTone,
} from '../lib/format';
import {
  BLOOD_GROUPS,
  type BloodRequest,
  type BloodStockRequest,
  type DonationVisit,
  type Hospital,
  type OtherHospitalStock,
  type QueueStatus,
  type StockRequestStatus,
} from '../lib/types';

type ProfileForm = {
  name: string;
  address: string;
  representative_name: string;
  phone: string;
  contact_email: string;
  latitude: string;
  longitude: string;
  arrival_instructions: string;
  blood_bank_floor: string;
  blood_bank_room: string;
  blood_bank_bed: string;
  donation_days: string;
  donation_open_time: string;
  donation_close_time: string;
};

const STOCK_GROUPS = ['O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-'] as const;

type StockFilter = 'ALL' | StockRequestStatus;
const STOCK_FILTERS: { value: StockFilter; label: string }[] = [
  { value: 'ALL', label: 'All' },
  { value: 'PENDING', label: 'Pending' },
  { value: 'APPROVED', label: 'Approved' },
  { value: 'REJECTED', label: 'Rejected' },
  { value: 'CANCELLED', label: 'Cancelled' },
];

function stockStatusLabel(status: StockRequestStatus): string {
  if (status === 'PENDING') return 'Pending';
  if (status === 'APPROVED') return 'Approved';
  if (status === 'REJECTED') return 'Rejected';
  return 'Cancelled';
}

function stockStatusTone(status: StockRequestStatus): 'amber' | 'green' | 'slate' {
  if (status === 'APPROVED') return 'green';
  if (status === 'PENDING') return 'amber';
  return 'slate';
}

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

function formFrom(hospital: Hospital | null): ProfileForm {
  return {
    name: hospital?.name ?? '',
    address: hospital?.address ?? '',
    representative_name: hospital?.representative_name ?? '',
    phone: hospital?.phone ?? '',
    contact_email: hospital?.contact_email ?? '',
    latitude: hospital?.latitude != null ? String(hospital.latitude) : '',
    longitude: hospital?.longitude != null ? String(hospital.longitude) : '',
    arrival_instructions: hospital?.arrival_instructions ?? '',
    blood_bank_floor: hospital?.blood_bank_floor ?? '',
    blood_bank_room: hospital?.blood_bank_room ?? '',
    blood_bank_bed: hospital?.blood_bank_bed ?? '',
    donation_days: hospital?.donation_days ?? '',
    donation_open_time: hospital?.donation_open_time ?? '',
    donation_close_time: hospital?.donation_close_time ?? '',
  };
}

const STATUS_TEXT: Record<Hospital['status'], string> = {
  PENDING: 'Waiting for review',
  SUBMITTED: 'Waiting for review',
  UNDER_REVIEW: 'Under review',
  APPROVED: 'Verified',
  REJECTED: 'Rejected',
  SUSPENDED: 'Suspended',
};

function statusToneFor(status: Hospital['status']) {
  if (status === 'APPROVED') return 'green' as const;
  if (status === 'REJECTED' || status === 'SUSPENDED') return 'slate' as const;
  return 'amber' as const;
}

function VisitRow({
  visit,
  busy,
  queue,
  onSchedule,
  onComplete,
  onCancel,
}: {
  visit: DonationVisit;
  busy: string;
  queue?: QueueStatus;
  onSchedule: (id: string, when: string, place: string) => void;
  onComplete: (id: string) => void;
  onCancel: (id: string) => void;
}) {
  const isOpen = visit.status === 'REQUESTED' || visit.status === 'SCHEDULED';
  const [when, setWhen] = useState(
    visit.scheduled_at
      ? toLocalInput(new Date(visit.scheduled_at))
      : toLocalInput(new Date(Date.now() + 24 * 3600 * 1000)),
  );
  const [place, setPlace] = useState(visit.place ?? '');
  const working = busy === `visit-${visit.id}`;

  return (
    <li className="rounded-xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold text-ink-900">
          {visit.donor?.full_name ?? 'Donor'}
        </span>
        {visit.donor?.blood_group ? (
          <span className="pill-brand">{visit.donor.blood_group}</span>
        ) : null}
        <StatusBadge tone={visitTone(visit.status)}>{visitLabel(visit.status)}</StatusBadge>
      </div>
      <p className="mt-1 text-xs text-ink-500">
        {visit.donor?.phone ?? 'Phone not shared'} · asked {formatDateTime(visit.requested_at)}
        {visit.donor?.last_donation_date
          ? ` · last donated ${visit.donor.last_donation_date}`
          : ''}
      </p>
      {visit.scheduled_at ? (
        <p className="mt-1 text-xs text-ink-600">
          Time {formatDateTime(visit.scheduled_at)}
          {visit.place ? ` · ${visit.place}` : ''}
        </p>
      ) : null}
      {visit.queue_token ? (
        <p className="mt-1 text-xs font-medium text-emerald-700">
          Queue token {visit.queue_token}
          {queue && queueStatusText(queue) ? ` · ${queueStatusText(queue)}` : ''}
        </p>
      ) : null}
      {isOpen ? (
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <div>
            <label className="label" htmlFor={`when-${visit.id}`}>
              Time
            </label>
            <input
              id={`when-${visit.id}`}
              type="datetime-local"
              className="input"
              value={when}
              onChange={(e) => setWhen(e.target.value)}
            />
          </div>
          <div className="min-w-[180px] flex-1">
            <label className="label" htmlFor={`place-${visit.id}`}>
              Place
            </label>
            <input
              id={`place-${visit.id}`}
              className="input"
              placeholder="For example: blood bank, second floor"
              value={place}
              onChange={(e) => setPlace(e.target.value)}
            />
          </div>
          <button
            type="button"
            className="btn-primary"
            disabled={working || !when || place.trim().length < 3}
            onClick={() => onSchedule(visit.id, when, place.trim())}
          >
            {visit.status === 'SCHEDULED' ? 'Change time' : 'Set time'}
          </button>
          {visit.status === 'SCHEDULED' ? (
            <button
              type="button"
              className="btn-outline"
              disabled={working}
              onClick={() => onComplete(visit.id)}
            >
              Completed
            </button>
          ) : null}
          <button
            type="button"
            className="btn-ghost"
            disabled={working}
            onClick={() => onCancel(visit.id)}
          >
            Cancel
          </button>
        </div>
      ) : null}
    </li>
  );
}

export function HospitalHomePage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [hospital, setHospital] = useState<Hospital | null>(null);
  const [canCreate, setCanCreate] = useState(false);
  const [form, setForm] = useState<ProfileForm>(formFrom(null));
  const [requests, setRequests] = useState<BloodRequest[]>([]);
  const [visits, setVisits] = useState<DonationVisit[]>([]);
  const [stock, setStock] = useState<Record<string, number>>({});
  const [otherHospitals, setOtherHospitals] = useState<OtherHospitalStock[]>([]);
  const [incomingStock, setIncomingStock] = useState<BloodStockRequest[]>([]);
  const [outgoingStock, setOutgoingStock] = useState<BloodStockRequest[]>([]);
  const [incomingFilter, setIncomingFilter] = useState<StockFilter>('ALL');
  const [outgoingFilter, setOutgoingFilter] = useState<StockFilter>('ALL');
  const [queueInfo, setQueueInfo] = useState<Record<string, QueueStatus>>({});
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState(
    () => (location.state as { notice?: string } | null)?.notice ?? '',
  );
  const [busy, setBusy] = useState('');
  const [loaded, setLoaded] = useState(false);

  const [request, setRequest] = useState({
    patient_reference: '',
    blood_group: 'O+',
    component: 'WHOLE_BLOOD',
    urgency: 'URGENT',
    units_required: '2',
    acceptance_target: '1',
    required_by: toLocalInput(new Date(Date.now() + 6 * 3600 * 1000)),
    requisition: null as File | null,
  });

  const load = useCallback(async () => {
    try {
      const [
        profileResponse,
        requestsResponse,
        visitsResponse,
        stockResponse,
        otherHospitalsResponse,
        stockRequestsResponse,
      ] = await Promise.all([
        api.get<{ hospital: Hospital; can_create_requests: boolean }>('/api/hospital/profile'),
        api.get<{ requests: BloodRequest[] }>('/api/hospital/requests'),
        api.get<{ visits: DonationVisit[] }>('/api/hospital/visits'),
        api.get<{ stock: Record<string, number> }>('/api/hospital/blood-stock'),
        api.get<{ hospitals: OtherHospitalStock[] }>('/api/hospital/blood-stock/hospitals'),
        api.get<{ incoming: BloodStockRequest[]; outgoing: BloodStockRequest[] }>(
          '/api/hospital/blood-stock/requests',
        ),
      ]);
      setHospital(profileResponse.data.hospital);
      setCanCreate(profileResponse.data.can_create_requests);
      setForm(formFrom(profileResponse.data.hospital));
      setRequests(requestsResponse.data.requests);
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
                `/api/hospital/visits/${visit.id}/queue`,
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
      setStock(stockResponse.data.stock);
      setOtherHospitals(otherHospitalsResponse.data.hospitals);
      setIncomingStock(stockRequestsResponse.data.incoming);
      setOutgoingStock(stockRequestsResponse.data.outgoing);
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
      await api.put('/api/hospital/profile', {
        name: form.name,
        address: form.address,
        representative_name: form.representative_name,
        phone: form.phone,
        contact_email: form.contact_email,
        latitude: Number(form.latitude),
        longitude: Number(form.longitude),
        arrival_instructions: form.arrival_instructions,
        blood_bank_floor: form.blood_bank_floor,
        blood_bank_room: form.blood_bank_room,
        blood_bank_bed: form.blood_bank_bed,
        donation_days: form.donation_days,
        donation_open_time: form.donation_open_time,
        donation_close_time: form.donation_close_time,
      });
      setNotice('Hospital details saved.');
      await load();
    });
  }

  function saveStock(event: React.FormEvent) {
    event.preventDefault();
    void run('stock', async () => {
      const payload: Record<string, number> = {};
      for (const group of STOCK_GROUPS) payload[group] = Number(stock[group] ?? 0);
      await api.put('/api/hospital/blood-stock', { stock: payload });
      setNotice('Blood availability saved.');
      await load();
    });
  }

  function approveStockRequest(requestId: string) {
    void run(`approve-${requestId}`, async () => {
      const response = await api.post<{ message: string }>(
        `/api/hospital/blood-stock/requests/${requestId}/approve`,
      );
      setNotice(response.data.message);
      await load();
    });
  }

  function rejectStockRequest(requestId: string) {
    void run(`reject-${requestId}`, async () => {
      const response = await api.post<{ message: string }>(
        `/api/hospital/blood-stock/requests/${requestId}/reject`,
      );
      setNotice(response.data.message);
      await load();
    });
  }

  function cancelStockRequest(requestId: string) {
    void run(`cancel-${requestId}`, async () => {
      const response = await api.post<{ message: string }>(
        `/api/hospital/blood-stock/requests/${requestId}/cancel`,
      );
      setNotice(response.data.message);
      await load();
    });
  }

  function uploadDocument(event: React.FormEvent) {
    event.preventDefault();
    if (!file) {
      setError('Choose a file first.');
      return;
    }
    void run('upload', async () => {
      const body = new FormData();
      body.append('doc_type', 'LICENCE');
      body.append('file', file);
      await api.post('/api/hospital/documents', body, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setFile(null);
      setNotice('Document uploaded.');
      await load();
    });
  }

  function submitVerification() {
    void run('submit', async () => {
      await api.post('/api/hospital/submit-verification');
      setNotice('Submitted. An administrator will review it.');
      await load();
    });
  }

  function createRequest(event: React.FormEvent) {
    event.preventDefault();
    if (!request.requisition) {
      setError('Attach the requisition slip.');
      return;
    }
    void run('request', async () => {
      const body = new FormData();
      body.append('patient_reference', request.patient_reference);
      body.append('blood_group', request.blood_group);
      body.append('component', request.component);
      body.append('urgency', request.urgency);
      body.append('units_required', request.units_required);
      body.append('acceptance_target', request.acceptance_target);
      body.append('required_by', new Date(request.required_by).toISOString());
      body.append('requisition', request.requisition!);
      await api.post('/api/hospital/requests', body, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setRequest({
        ...request,
        patient_reference: '',
        requisition: null,
        required_by: toLocalInput(new Date(Date.now() + 6 * 3600 * 1000)),
      });
      setNotice('Request created. Start a round to alert donors.');
      await load();
    });
  }

  function scheduleVisit(visitId: string, when: string, place: string) {
    void run(`visit-${visitId}`, async () => {
      await api.post(`/api/hospital/visits/${visitId}/schedule`, {
        scheduled_at: toOffsetIso(when),
        place,
      });
      setNotice('Visit scheduled. The donor was told.');
      await load();
    });
  }

  function completeVisit(visitId: string) {
    void run(`visit-${visitId}`, async () => {
      await api.post(`/api/hospital/visits/${visitId}/complete`);
      setNotice('Visit completed.');
      await load();
    });
  }

  function cancelVisit(visitId: string) {
    void run(`visit-${visitId}`, async () => {
      await api.post(`/api/hospital/visits/${visitId}/cancel`);
      setNotice('Visit cancelled. The donor was told.');
      await load();
    });
  }

  const documents = hospital?.documents ?? [];
  const openRequests = requests.filter((row) =>
    ['OPEN', 'ALERTING', 'PARTIALLY_ACCEPTED'].includes(row.status),
  ).length;
  const filteredIncoming = incomingStock.filter(
    (row) => incomingFilter === 'ALL' || row.status === incomingFilter,
  );
  const filteredOutgoing = outgoingStock.filter(
    (row) => outgoingFilter === 'ALL' || row.status === outgoingFilter,
  );

  if (!loaded) {
    return (
      <Layout>
        <PageHeader
          eyebrow="Hospital"
          title="Hospital workspace"
          subtitle="Details, licence documents and blood requests."
        />
        <div className="mt-8 grid gap-5 lg:grid-cols-3">
          <div className="space-y-5 lg:col-span-2">
            <Skeleton lines={6} />
            <Skeleton lines={4} />
          </div>
          <Skeleton lines={4} />
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <PageHeader
        eyebrow="Hospital"
        title={hospital?.name ?? 'Hospital workspace'}
        subtitle="Request creation opens only after administrator approval."
        actions={
          <div className="flex items-center gap-2">
            <Link to="/hospital/camps" className="btn-outline px-3 text-sm">
              Camps
            </Link>
            {hospital ? (
              <StatusBadge tone={statusToneFor(hospital.status)}>
                {STATUS_TEXT[hospital.status]}
              </StatusBadge>
            ) : null}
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

      {hospital?.rejection_reason ? (
        <div className="mt-6">
          <Alert tone="warn" title="Verification rejected">
            {hospital.rejection_reason}
          </Alert>
        </div>
      ) : null}
      {hospital?.suspension_reason ? (
        <div className="mt-6">
          <Alert tone="error" title="Account suspended">
            {hospital.suspension_reason}
          </Alert>
        </div>
      ) : null}

      <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard
          label="Verification"
          value={hospital ? STATUS_TEXT[hospital.status] : '—'}
          tone={hospital?.status === 'APPROVED' ? 'green' : 'amber'}
        />
        <StatCard label="Requests" value={String(requests.length)} hint="All time" />
        <StatCard
          label="Open requests"
          value={String(openRequests)}
          tone={openRequests > 0 ? 'brand' : 'slate'}
          hint="Still mobilising"
        />
        <StatCard
          label="Licence"
          value={hospital?.has_licence ? 'On file' : 'Not uploaded'}
          tone={hospital?.has_licence ? 'green' : 'amber'}
          hint="Private and audited"
        />
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Hospital details</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Use the registered address. The location is stored rounded to about 1 km.
                </p>
              </div>
            </div>
            <form className="card-body space-y-4" onSubmit={saveProfile}>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="label" htmlFor="name">
                    Hospital name
                  </label>
                  <input
                    id="name"
                    className="input"
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    required
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="label" htmlFor="address">
                    Registered address
                  </label>
                  <input
                    id="address"
                    className="input"
                    value={form.address}
                    onChange={(e) => setForm({ ...form, address: e.target.value })}
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="representative_name">
                    Authorised representative
                  </label>
                  <input
                    id="representative_name"
                    className="input"
                    value={form.representative_name}
                    onChange={(e) => setForm({ ...form, representative_name: e.target.value })}
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="phone">
                    Institutional phone
                  </label>
                  <input
                    id="phone"
                    className="input"
                    value={form.phone}
                    onChange={(e) => setForm({ ...form, phone: e.target.value })}
                    required
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="label" htmlFor="contact_email">
                    Blood bank email
                  </label>
                  <input
                    id="contact_email"
                    type="email"
                    className="input"
                    value={form.contact_email}
                    onChange={(e) => setForm({ ...form, contact_email: e.target.value })}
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
                <div>
                  <label className="label" htmlFor="blood_bank_floor">
                    Blood bank floor
                  </label>
                  <select
                    id="blood_bank_floor"
                    className="input"
                    value={form.blood_bank_floor}
                    onChange={(e) => setForm({ ...form, blood_bank_floor: e.target.value })}
                  >
                    <option value="">Choose the floor</option>
                    <option value="Ground floor">Ground floor</option>
                    <option value="First floor">First floor</option>
                    <option value="Second floor">Second floor</option>
                    <option value="Third floor">Third floor</option>
                    <option value="Fourth floor">Fourth floor</option>
                    <option value="Fifth floor">Fifth floor</option>
                  </select>
                </div>
                <div>
                  <label className="label" htmlFor="blood_bank_room">
                    Blood bank room number
                  </label>
                  <input
                    id="blood_bank_room"
                    className="input"
                    placeholder="For example: Room 12"
                    value={form.blood_bank_room}
                    onChange={(e) => setForm({ ...form, blood_bank_room: e.target.value })}
                  />
                  <p className="mt-1 text-xs text-ink-500">
                    Ground to Fourth floor: room 1 to 50. Fifth floor: room 41 to 55.
                  </p>
                </div>
                <div>
                  <label className="label" htmlFor="blood_bank_bed">
                    Blood bank bed number
                  </label>
                  <input
                    id="blood_bank_bed"
                    className="input"
                    placeholder="For example: Bed 4"
                    value={form.blood_bank_bed}
                    onChange={(e) => setForm({ ...form, blood_bank_bed: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label" htmlFor="donation_days">
                    Donation days
                  </label>
                  <input
                    id="donation_days"
                    className="input"
                    placeholder="For example: Monday to Saturday"
                    value={form.donation_days}
                    onChange={(e) => setForm({ ...form, donation_days: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label" htmlFor="donation_open_time">
                    Donation opens
                  </label>
                  <input
                    id="donation_open_time"
                    type="time"
                    className="input"
                    value={form.donation_open_time}
                    onChange={(e) => setForm({ ...form, donation_open_time: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label" htmlFor="donation_close_time">
                    Donation closes
                  </label>
                  <input
                    id="donation_close_time"
                    type="time"
                    className="input"
                    value={form.donation_close_time}
                    onChange={(e) => setForm({ ...form, donation_close_time: e.target.value })}
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="label" htmlFor="arrival_instructions">
                    Arrival instructions
                  </label>
                  <textarea
                    id="arrival_instructions"
                    className="input min-h-[80px]"
                    placeholder="For example: Ask for the blood bank on the second floor."
                    value={form.arrival_instructions}
                    onChange={(e) => setForm({ ...form, arrival_instructions: e.target.value })}
                  />
                </div>
              </div>
              <button type="submit" className="btn-primary" disabled={busy === 'profile'}>
                {busy === 'profile' ? 'Saving…' : 'Save details'}
              </button>
            </form>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Blood availability</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Units of each blood group in your blood bank. Clinic reception sees these numbers.
                </p>
              </div>
            </div>
            <form onSubmit={saveStock}>
              <div className="grid gap-4 sm:grid-cols-4">
                {STOCK_GROUPS.map((group) => (
                  <div key={group}>
                    <label className="label" htmlFor={`stock-${group}`}>
                      {group} (units)
                    </label>
                    <input
                      id={`stock-${group}`}
                      type="number"
                      min={0}
                      max={9999}
                      className="input"
                      value={stock[group] ?? 0}
                      onChange={(e) =>
                        setStock({ ...stock, [group]: e.target.value === '' ? 0 : Number(e.target.value) })
                      }
                    />
                  </div>
                ))}
              </div>
              <button type="submit" className="btn-primary mt-4" disabled={busy === 'stock'}>
                {busy === 'stock' ? 'Saving…' : 'Save blood availability'}
              </button>
            </form>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Blood requests</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Incoming requests need your approve or reject. Nothing is approved automatically.
                </p>
              </div>
            </div>
            <div className="card-body space-y-5">
              <div>
                <p className="eyebrow">Incoming requests for your blood bank</p>
                {incomingStock.length === 0 ? (
                  <p className="mt-2 text-sm text-ink-500">
                    No hospital has requested blood from you yet.
                  </p>
                ) : (
                  <>
                    <div
                      className="mt-2 flex flex-wrap gap-1.5"
                      role="group"
                      aria-label="Filter incoming requests"
                    >
                      {STOCK_FILTERS.map((filter) => (
                        <button
                          key={filter.value}
                          type="button"
                          aria-pressed={incomingFilter === filter.value}
                          className={
                            incomingFilter === filter.value
                              ? 'rounded-lg bg-brand-600 px-2.5 py-1 text-xs font-semibold text-white'
                              : 'rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-medium text-ink-600 hover:bg-slate-200'
                          }
                          onClick={() => setIncomingFilter(filter.value)}
                        >
                          {filter.label}
                        </button>
                      ))}
                    </div>
                    {filteredIncoming.length === 0 ? (
                      <p className="mt-2 text-sm text-ink-500">
                        No incoming requests match this filter.
                      </p>
                    ) : (
                      <ul className="mt-2 space-y-3">
                        {filteredIncoming.map((row) => (
                          <li key={row.id} className="rounded-xl border border-slate-200 p-4">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div>
                                <p className="text-sm font-semibold text-ink-900">
                                  {row.requester?.name ?? 'Hospital'}
                                </p>
                                <p className="mt-0.5 text-xs text-ink-500">
                                  Requests {row.units} unit{row.units === 1 ? '' : 's'} of{' '}
                                  {row.blood_group} · {formatDateTime(row.created_at)}
                                </p>
                                {row.requester?.phone ? (
                                  <p className="mt-0.5 text-xs text-ink-500">
                                    Phone: {row.requester.phone}
                                  </p>
                                ) : null}
                              </div>
                              <StatusBadge tone={stockStatusTone(row.status)}>
                                {stockStatusLabel(row.status)}
                              </StatusBadge>
                            </div>
                            {row.status === 'PENDING' ? (
                              <div className="mt-3 flex flex-wrap gap-2">
                                <button
                                  type="button"
                                  className="btn-primary px-3 text-sm"
                                  disabled={busy === `approve-${row.id}`}
                                  onClick={() => approveStockRequest(row.id)}
                                >
                                  {busy === `approve-${row.id}` ? 'Approving…' : 'Approve'}
                                </button>
                                <button
                                  type="button"
                                  className="btn-outline px-3 text-sm"
                                  disabled={busy === `reject-${row.id}`}
                                  onClick={() => rejectStockRequest(row.id)}
                                >
                                  {busy === `reject-${row.id}` ? 'Rejecting…' : 'Reject'}
                                </button>
                              </div>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}
              </div>
              <div className="border-t border-slate-100 pt-4">
                <p className="eyebrow">Your requests to other hospitals</p>
                {outgoingStock.length === 0 ? (
                  <p className="mt-2 text-sm text-ink-500">
                    You have not requested blood from another hospital yet.
                  </p>
                ) : (
                  <>
                    <div
                      className="mt-2 flex flex-wrap gap-1.5"
                      role="group"
                      aria-label="Filter your requests"
                    >
                      {STOCK_FILTERS.map((filter) => (
                        <button
                          key={filter.value}
                          type="button"
                          aria-pressed={outgoingFilter === filter.value}
                          className={
                            outgoingFilter === filter.value
                              ? 'rounded-lg bg-brand-600 px-2.5 py-1 text-xs font-semibold text-white'
                              : 'rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-medium text-ink-600 hover:bg-slate-200'
                          }
                          onClick={() => setOutgoingFilter(filter.value)}
                        >
                          {filter.label}
                        </button>
                      ))}
                    </div>
                    {filteredOutgoing.length === 0 ? (
                      <p className="mt-2 text-sm text-ink-500">
                        No outgoing requests match this filter.
                      </p>
                    ) : (
                      <ul className="mt-2 space-y-3">
                        {filteredOutgoing.map((row) => (
                          <li key={row.id} className="rounded-xl border border-slate-200 p-4">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div>
                                <p className="text-sm font-semibold text-ink-900">
                                  {row.supplier?.name ?? 'Hospital'}
                                </p>
                                <p className="mt-0.5 text-xs text-ink-500">
                                  {row.units} unit{row.units === 1 ? '' : 's'} of {row.blood_group} ·
                                  asked {formatDateTime(row.created_at)}
                                </p>
                              </div>
                              <StatusBadge tone={stockStatusTone(row.status)}>
                                {stockStatusLabel(row.status)}
                              </StatusBadge>
                            </div>
                            {row.status === 'PENDING' ? (
                              <div className="mt-3 flex flex-wrap gap-2">
                                <button
                                  type="button"
                                  className="btn-outline px-3 text-sm"
                                  disabled={busy === `cancel-${row.id}`}
                                  onClick={() => cancelStockRequest(row.id)}
                                >
                                  {busy === `cancel-${row.id}` ? 'Cancelling…' : 'Cancel request'}
                                </button>
                              </div>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}
              </div>
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">
                  Blood availability in other hospitals
                </h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Approved hospitals and their recorded stock. Request blood and wait for the
                  hospital to approve or reject it.
                </p>
              </div>
            </div>
            <div className="card-body space-y-3">
              {otherHospitals.length === 0 ? (
                <EmptyState
                  icon="building"
                  title="No other hospital is listed"
                  hint="Other approved hospitals appear here with their blood availability."
                />
              ) : (
                <ul className="space-y-2 sm:max-h-[560px] sm:overflow-y-auto sm:pr-1">
                  {otherHospitals.map((row) => (
                    <li key={row.id} className="rounded-xl border border-slate-200 p-3">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-sm font-semibold text-ink-900">{row.name}</p>
                          {row.address ? (
                            <p className="text-xs text-ink-500">{row.address}</p>
                          ) : null}
                          {row.blood_bank_floor || row.blood_bank_room || row.blood_bank_bed ? (
                            <p className="mt-1 text-xs text-ink-600">
                              {[row.blood_bank_floor, row.blood_bank_room, row.blood_bank_bed]
                                .filter(Boolean)
                                .join(' · ')}
                            </p>
                          ) : null}
                        </div>
                        <button
                          type="button"
                          className="btn-outline px-3 text-sm"
                          disabled={!canCreate}
                          onClick={() => navigate(`/hospital/request-blood/${row.id}`)}
                        >
                          Request blood
                        </button>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {STOCK_GROUPS.map((group) => {
                          const units = row.stock[group] ?? 0;
                          if (units > 0 && canCreate) {
                            return (
                              <button
                                key={group}
                                type="button"
                                title={`Request ${group} from ${row.name}`}
                                aria-label={`Request ${group} from ${row.name}`}
                                className="rounded-lg bg-emerald-50 px-2 py-1 text-xs font-medium text-emerald-800 ring-1 ring-transparent transition hover:bg-emerald-100 hover:ring-emerald-300"
                                onClick={() =>
                                  navigate(
                                    `/hospital/request-blood/${row.id}?group=${encodeURIComponent(group)}`,
                                  )
                                }
                              >
                                {group} {units}
                              </button>
                            );
                          }
                          return (
                            <span
                              key={group}
                              className={`rounded-lg px-2 py-1 text-xs font-medium ${
                                units > 0
                                  ? 'bg-emerald-50 text-emerald-800'
                                  : 'bg-slate-100 text-ink-500'
                              }`}
                            >
                              {group} {units}
                            </span>
                          );
                        })}
                      </div>
                      {canCreate ? (
                        <p className="mt-1.5 text-xs text-ink-500">
                          Select a blood group with units to request it directly.
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
              {!canCreate ? (
                <p className="hint">Only an approved hospital can request blood.</p>
              ) : null}
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Licence document</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  PDF, PNG or JPG, up to 5 MB. Stored privately.
                </p>
              </div>
              {hospital && hospital.status !== 'APPROVED' ? (
                <button
                  type="button"
                  className="btn-outline px-3 text-sm"
                  onClick={submitVerification}
                  disabled={busy === 'submit'}
                >
                  Submit for review
                </button>
              ) : null}
            </div>
            <div className="card-body space-y-4">
              <form className="flex flex-wrap items-end gap-3" onSubmit={uploadDocument}>
                <div className="min-w-[220px] flex-1">
                  <span className="label">Licence file</span>
                  <FileField
                    id="licence"
                    accept=".pdf,.png,.jpg,.jpeg"
                    file={file}
                    hint="PDF, PNG or JPG, up to 5 MB"
                    onChange={setFile}
                  />
                </div>
                <button type="submit" className="btn-outline" disabled={busy === 'upload'}>
                  {busy === 'upload' ? 'Uploading…' : 'Upload'}
                </button>
              </form>

              {documents.length === 0 ? (
                <EmptyState
                  icon="consent"
                  title="No document uploaded yet"
                  hint="Upload the hospital licence, then submit for review."
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {documents.map((doc) => (
                    <li key={doc.id} className="flex items-center justify-between gap-3 py-2.5">
                      <div className="min-w-0">
                        <p className="break-words text-sm font-medium text-ink-900">
                          {doc.doc_type} · {doc.original_name}
                        </p>
                        <p className="text-xs text-ink-500">
                          {Math.ceil(doc.size_bytes / 1024)} KB · {formatDateTime(doc.uploaded_at)}
                        </p>
                      </div>
                      <a
                        className="btn-ghost px-3 text-sm"
                        href={`/api/hospital/documents/${doc.id}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        <Icon name="consent" />
                        Open
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          {canCreate ? (
            <section className="card">
              <div className="card-head">
                <div>
                  <h2 className="text-base font-semibold text-ink-900">New blood request</h2>
                  <p className="mt-0.5 text-sm text-ink-500">
                    Attach the requisition slip. The patient reference stays in your hospital.
                  </p>
                </div>
              </div>
              <form className="card-body space-y-4" onSubmit={createRequest}>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="label" htmlFor="patient_reference">
                      Patient reference
                    </label>
                    <input
                      id="patient_reference"
                      className="input"
                      value={request.patient_reference}
                      onChange={(e) =>
                        setRequest({ ...request, patient_reference: e.target.value })
                      }
                      required
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="request_group">
                      Blood group
                    </label>
                    <select
                      id="request_group"
                      className="input"
                      value={request.blood_group}
                      onChange={(e) => setRequest({ ...request, blood_group: e.target.value })}
                    >
                      {BLOOD_GROUPS.map((group) => (
                        <option key={group} value={group}>
                          {group}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="component">
                      Component
                    </label>
                    <select
                      id="component"
                      className="input"
                      value={request.component}
                      onChange={(e) => setRequest({ ...request, component: e.target.value })}
                    >
                      <option value="WHOLE_BLOOD">Whole blood</option>
                      <option value="PACKED_RED_CELLS">Packed red cells</option>
                      <option value="PLATELETS">Platelets</option>
                      <option value="PLASMA">Plasma</option>
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="urgency">
                      Urgency
                    </label>
                    <select
                      id="urgency"
                      className="input"
                      value={request.urgency}
                      onChange={(e) => setRequest({ ...request, urgency: e.target.value })}
                    >
                      <option value="URGENT">Urgent</option>
                      <option value="ROUTINE">Routine</option>
                      <option value="CRITICAL">Critical</option>
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="units_required">
                      Units required
                    </label>
                    <input
                      id="units_required"
                      className="input"
                      inputMode="numeric"
                      value={request.units_required}
                      onChange={(e) => setRequest({ ...request, units_required: e.target.value })}
                      required
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="acceptance_target">
                      Acceptance target
                    </label>
                    <input
                      id="acceptance_target"
                      className="input"
                      inputMode="numeric"
                      value={request.acceptance_target}
                      onChange={(e) =>
                        setRequest({ ...request, acceptance_target: e.target.value })
                      }
                      required
                    />
                    <p className="hint">How many donors must accept to stop automatic alerts.</p>
                  </div>
                  <div>
                    <label className="label" htmlFor="required_by">
                      Required by
                    </label>
                    <input
                      id="required_by"
                      type="datetime-local"
                      className="input"
                      value={request.required_by}
                      onChange={(e) => setRequest({ ...request, required_by: e.target.value })}
                      required
                    />
                  </div>
                  <div>
                    <span className="label">Requisition slip</span>
                    <FileField
                      id="requisition"
                      accept=".pdf,.png,.jpg,.jpeg"
                      file={request.requisition}
                      hint="PDF, PNG or JPG, up to 5 MB"
                      onChange={(next) => setRequest({ ...request, requisition: next })}
                      required
                    />
                  </div>
                </div>
                <button type="submit" className="btn-primary" disabled={busy === 'request'}>
                  {busy === 'request' ? 'Creating…' : 'Create request'}
                </button>
              </form>
            </section>
          ) : null}

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Patients</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Blood group, and how many donors the app can alert now. {requests.length} in
                  total.
                </p>
              </div>
            </div>
            <div className="card-body">
              {requests.length === 0 ? (
                <EmptyState
                  icon="building"
                  title="No request yet"
                  hint="Create a request after verification. You can start a round at once."
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {requests.map((row) => (
                    <li key={row.id} className="py-3 first:pt-0 last:pb-0">
                      <Link
                        to={`/hospital/requests/${row.id}`}
                        className="block rounded-lg hover:bg-slate-50"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-ink-900">
                            {row.patient_reference}
                          </span>
                          <span className="pill-brand">{row.blood_group}</span>
                          {row.availability ? (
                            <StatusBadge tone={availabilityTone(row.availability.status)}>
                              {availabilityLabel(row.availability)}
                            </StatusBadge>
                          ) : null}
                          <StatusBadge tone={statusTone(row.status)}>
                            {statusLabel(row.status)}
                          </StatusBadge>
                        </div>
                        <p className="mt-1 text-xs text-ink-500">
                          {humanComponent(row.component)} · {row.progress?.accepted ?? 0} of{' '}
                          {row.acceptance_target} accepted · needed by{' '}
                          {formatDateTime(row.required_by)}
                          {row.availability && row.availability.status !== 'UNKNOWN'
                            ? ` · checked within ${row.availability.radius_km} km`
                            : ''}
                        </p>
                        <div className="mt-1.5 max-w-xs">
                          <ProgressBar
                            accepted={row.progress?.accepted ?? 0}
                            target={row.acceptance_target}
                          />
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>
          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="text-base font-semibold text-ink-900">Donation visits</h2>
                <p className="mt-0.5 text-sm text-ink-500">
                  Donors who asked to give blood here. Set a time and a place.
                </p>
              </div>
            </div>
            <div className="card-body">
              {visits.length === 0 ? (
                <EmptyState
                  icon="drop"
                  title="No donor asked yet"
                  hint="A donor picks your hospital on their own page."
                />
              ) : (
                <ul className="space-y-3">
                  {visits.map((visit) => (
                    <VisitRow
                      key={visit.id}
                      visit={visit}
                      busy={busy}
                      queue={queueInfo[visit.id]}
                      onSchedule={scheduleVisit}
                      onComplete={completeVisit}
                      onCancel={cancelVisit}
                    />
                  ))}
                </ul>
              )}
            </div>
          </section>
        </div>

        <div className="space-y-5 self-start">
          <NotificationsPanel />
          <section className="card">
            <div className="card-body">
              <p className="eyebrow">Verification</p>
              <ol className="mt-3 space-y-2 text-sm text-ink-600">
                <li>1. Save hospital details.</li>
                <li>2. Upload the licence document.</li>
                <li>3. Submit for review.</li>
                <li>4. An administrator approves or rejects it.</li>
              </ol>
            </div>
          </section>
        </div>
      </div>
    </Layout>
  );
}

