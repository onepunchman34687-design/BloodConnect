import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { formatDateTime, humanComponent, statusLabel } from '../lib/format';

type PublicRequest = {
  id: string;
  blood_group: string;
  component: string;
  urgency: string;
  status: string;
  units_required: number;
  required_by: string;
  hospital: {
    id: string;
    name: string | null;
    address: string | null;
    phone: string | null;
    blood_bank_floor: string | null;
    blood_bank_room: string | null;
    blood_bank_bed: string | null;
    donation_days: string | null;
    donation_open_time: string | null;
    donation_close_time: string | null;
  } | null;
  privacy_note: string;
};

export function ShareableRequestPage() {
  const { id } = useParams<{ id: string }>();
  const [request, setRequest] = useState<PublicRequest | null>(null);
  const [error, setError] = useState('');
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setError('');
    try {
      const response = await api.get<{ request: PublicRequest }>(`/api/community/requests/${id}`);
      setRequest(response.data.request);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoaded(true);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <Layout>
      <PageHeader
        eyebrow="Shared blood request"
        title="Blood request details"
        subtitle="Private patient and donor details are not shown."
        actions={
          <Link to="/map" className="btn-outline">
            Open map
          </Link>
        }
      />
      {error ? <div className="mt-6"><Alert tone="error">{error}</Alert></div> : null}
      {!loaded ? (
        <div className="mt-6 text-sm text-ink-500">Loading request…</div>
      ) : request ? (
        <section className="card mt-6 animate-fade-up">
          <div className="card-body space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="pill-brand">{request.blood_group}</span>
              <span className="text-sm font-medium text-ink-900">{humanComponent(request.component)}</span>
              <span className="pill-amber">{request.urgency}</span>
              <span className="pill-slate">{statusLabel(request.status)}</span>
            </div>
            <p className="text-sm text-ink-700">
              {request.units_required} unit{request.units_required === 1 ? '' : 's'} needed by{' '}
              {formatDateTime(request.required_by)}
            </p>
            {request.hospital ? (
              <div className="rounded-xl border border-slate-200 p-4">
                <p className="text-sm font-semibold text-ink-900">{request.hospital.name}</p>
                <p className="mt-1 text-xs text-ink-500">{request.hospital.address}</p>
                {request.hospital.phone ? (
                  <p className="mt-1 text-xs text-ink-500">Phone: {request.hospital.phone}</p>
                ) : null}
                <p className="mt-2 text-xs text-ink-600">
                  {[request.hospital.blood_bank_floor, request.hospital.blood_bank_room, request.hospital.blood_bank_bed]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
                <p className="mt-1 text-xs text-ink-600">
                  {request.hospital.donation_open_time && request.hospital.donation_close_time
                    ? `${request.hospital.donation_days || 'Open'} ${request.hospital.donation_open_time}–${request.hospital.donation_close_time}`
                    : 'Call the hospital for the donation time.'}
                </p>
              </div>
            ) : null}
            <Alert tone="info">{request.privacy_note}</Alert>
            <p className="text-sm text-ink-600">
              To help, log in as a donor or contact the hospital directly. Do not share patient details.
            </p>
          </div>
        </section>
      ) : null}
    </Layout>
  );
}
