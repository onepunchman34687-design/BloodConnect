import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { formatDateTime, toLocalInput, toOffsetIso } from '../lib/format';
import type { Camp } from '../lib/types';

export function HospitalCampsPage() {
  const [camps, setCamps] = useState<Camp[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [form, setForm] = useState({
    title: '',
    description: '',
    venue: '',
    address: '',
    latitude: '',
    longitude: '',
    starts_at: toLocalInput(new Date(Date.now() + 24 * 3600 * 1000)),
    ends_at: toLocalInput(new Date(Date.now() + 26 * 3600 * 1000)),
    contact_name: '',
    contact_phone: '',
    contact_email: '',
    capacity: '',
  });

  const load = useCallback(async () => {
    try {
      const response = await api.get<{ camps: Camp[] }>('/api/hospital/camps');
      setCamps(response.data.camps);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function createCamp(event: React.FormEvent) {
    event.preventDefault();
    setBusy('create');
    setError('');
    setNotice('');
    try {
      await api.post('/api/hospital/camps', {
        title: form.title,
        description: form.description,
        venue: form.venue,
        address: form.address,
        latitude: Number(form.latitude),
        longitude: Number(form.longitude),
        starts_at: toOffsetIso(form.starts_at),
        ends_at: toOffsetIso(form.ends_at),
        contact_name: form.contact_name,
        contact_phone: form.contact_phone,
        contact_email: form.contact_email,
        capacity: form.capacity ? Number(form.capacity) : null,
      });
      setNotice('Camp created. Nearby donors were notified.');
      setForm({
        ...form,
        title: '',
        description: '',
        venue: '',
        address: '',
      });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy('');
    }
  }

  async function cancelCamp(campId: string) {
    setBusy(campId);
    setError('');
    setNotice('');
    try {
      await api.post(`/api/hospital/camps/${campId}/cancel`);
      setNotice('Camp cancelled.');
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy('');
    }
  }

  return (
    <Layout>
      <PageHeader
        eyebrow="Hospital"
        title="Donation camps"
        subtitle="Create and manage donation camps. Nearby donors are notified."
        actions={
          <Link to="/hospital" className="btn-outline">
            Back
          </Link>
        }
      />
      {error ? <div className="mt-6"><Alert tone="error">{error}</Alert></div> : null}
      {notice ? <div className="mt-6"><Alert tone="success">{notice}</Alert></div> : null}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="card">
          <div className="card-head">
            <h2 className="text-base font-semibold text-ink-900">New camp</h2>
          </div>
          <form className="card-body space-y-4" onSubmit={createCamp}>
            <div>
              <label className="label" htmlFor="title">Title</label>
              <input id="title" className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
            </div>
            <div>
              <label className="label" htmlFor="venue">Venue</label>
              <input id="venue" className="input" value={form.venue} onChange={(e) => setForm({ ...form, venue: e.target.value })} required />
            </div>
            <div>
              <label className="label" htmlFor="address">Address</label>
              <input id="address" className="input" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="latitude">Latitude</label>
                <input id="latitude" className="input" value={form.latitude} onChange={(e) => setForm({ ...form, latitude: e.target.value })} required />
              </div>
              <div>
                <label className="label" htmlFor="longitude">Longitude</label>
                <input id="longitude" className="input" value={form.longitude} onChange={(e) => setForm({ ...form, longitude: e.target.value })} required />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="starts_at">Starts</label>
                <input id="starts_at" type="datetime-local" className="input" value={form.starts_at} onChange={(e) => setForm({ ...form, starts_at: e.target.value })} required />
              </div>
              <div>
                <label className="label" htmlFor="ends_at">Ends</label>
                <input id="ends_at" type="datetime-local" className="input" value={form.ends_at} onChange={(e) => setForm({ ...form, ends_at: e.target.value })} required />
              </div>
            </div>
            <div>
              <label className="label" htmlFor="capacity">Capacity</label>
              <input id="capacity" type="number" min={1} className="input" value={form.capacity} onChange={(e) => setForm({ ...form, capacity: e.target.value })} />
            </div>
            <div>
              <label className="label" htmlFor="description">Description</label>
              <textarea id="description" className="input min-h-[80px]" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </div>
            <button type="submit" className="btn-primary" disabled={busy === 'create'}>
              {busy === 'create' ? 'Creating…' : 'Create camp'}
            </button>
          </form>
        </section>

        <section className="card">
          <div className="card-head">
            <h2 className="text-base font-semibold text-ink-900">My camps</h2>
          </div>
          <div className="card-body">
            {camps.length === 0 ? (
              <EmptyState icon="building" title="No camps yet" />
            ) : (
              <ul className="space-y-3">
                {camps.map((camp) => (
                  <li key={camp.id} className="rounded-xl border border-slate-200 p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-ink-900">{camp.title}</span>
                      <span className="pill-brand">{camp.status}</span>
                    </div>
                    <p className="mt-1 text-xs text-ink-500">{camp.venue}</p>
                    <p className="mt-1 text-xs text-ink-600">
                      {formatDateTime(camp.starts_at)} to {formatDateTime(camp.ends_at)} · {camp.registered_count}
                      {camp.capacity ? ` / ${camp.capacity}` : ''} registered
                    </p>
                    {camp.status !== 'COMPLETED' && camp.status !== 'CANCELLED' ? (
                      <button
                        type="button"
                        className="btn-ghost mt-3"
                        disabled={busy === camp.id}
                        onClick={() => cancelCamp(camp.id)}
                      >
                        Cancel camp
                      </button>
                    ) : null}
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
