import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { useAuth } from '../context/AuthContext';
import { formatDateTime } from '../lib/format';
import type { Camp, Campaign } from '../lib/types';

export function CommunityPage() {
  const { user } = useAuth();
  const [camps, setCamps] = useState<Camp[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [hospitals, setHospitals] = useState<any[]>([]);
  const [requests, setRequests] = useState<any[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');

  const load = useCallback(async () => {
    try {
      const [campResponse, campaignResponse, hospitalResponse, requestResponse] = await Promise.all([
        api.get<{ camps: Camp[] }>('/api/community/camps'),
        api.get<{ campaigns: Campaign[] }>('/api/community/campaigns'),
        api.get<{ hospitals: any[] }>('/api/community/hospitals'),
        api.get<{ requests: any[] }>('/api/community/requests/shareable'),
      ]);
      setCamps(campResponse.data.camps);
      setCampaigns(campaignResponse.data.campaigns);
      setHospitals(hospitalResponse.data.hospitals);
      setRequests(requestResponse.data.requests);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function register(campId: string) {
    setBusy(campId);
    setError('');
    setNotice('');
    try {
      await api.post(`/api/donor/camps/${campId}/register`);
      setNotice('Registered for the camp.');
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy('');
    }
  }

  async function cancel(campId: string) {
    setBusy(campId);
    setError('');
    setNotice('');
    try {
      await api.delete(`/api/donor/camps/${campId}/register`);
      setNotice('Registration cancelled.');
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
        eyebrow="Community"
        title="Donation camps and community"
        subtitle="Find camps, awareness campaigns, verified hospitals and shareable requests."
      />
      {error ? <div className="mt-6"><Alert tone="error">{error}</Alert></div> : null}
      {notice ? <div className="mt-6"><Alert tone="success">{notice}</Alert></div> : null}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="text-base font-semibold text-ink-900">Donation camps</h2>
              <p className="mt-0.5 text-sm text-ink-500">Upcoming and ongoing camps near you.</p>
            </div>
          </div>
          <div className="card-body">
            {camps.length === 0 ? (
              <EmptyState icon="building" title="No camps yet" hint="Hospitals can create camps." />
            ) : (
              <ul className="space-y-3">
                {camps.map((camp) => (
                  <li key={camp.id} className="hover-lift animate-fade-up rounded-xl border border-slate-200 p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-ink-900">{camp.title}</span>
                      <span className="pill-brand">{camp.status}</span>
                      {camp.registered ? <span className="text-xs font-medium text-emerald-700">Registered</span> : null}
                    </div>
                    <p className="mt-1 text-xs text-ink-500">
                      {camp.venue}
                      {camp.address ? ` · ${camp.address}` : ''}
                    </p>
                    <p className="mt-1 text-xs text-ink-600">
                      {formatDateTime(camp.starts_at)} to {formatDateTime(camp.ends_at)} · {camp.registered_count}
                      {camp.capacity ? ` / ${camp.capacity}` : ''} registered
                    </p>
                    {camp.hospital?.name ? (
                      <p className="mt-1 text-xs text-ink-500">By {camp.hospital.name}</p>
                    ) : null}
                    {user?.role === 'DONOR' ? (
                      <div className="mt-3">
                        {camp.registered ? (
                          <button
                            type="button"
                            className="btn-ghost"
                            disabled={busy === camp.id}
                            onClick={() => cancel(camp.id)}
                          >
                            Cancel registration
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="btn-primary"
                            disabled={busy === camp.id || camp.status !== 'UPCOMING'}
                            onClick={() => register(camp.id)}
                          >
                            Register
                          </button>
                        )}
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
              <h2 className="text-base font-semibold text-ink-900">Awareness campaigns</h2>
              <p className="mt-0.5 text-sm text-ink-500">Published campaigns.</p>
            </div>
          </div>
          <div className="card-body">
            {campaigns.length === 0 ? (
              <EmptyState icon="consent" title="No campaigns yet" />
            ) : (
              <ul className="space-y-3">
                {campaigns.map((campaign) => (
                  <li key={campaign.id} className="hover-lift animate-fade-up rounded-xl border border-slate-200 p-4">
                    <p className="text-sm font-semibold text-ink-900">{campaign.title}</p>
                    <p className="mt-1 text-xs text-ink-500">{campaign.category}</p>
                    <p className="mt-2 whitespace-pre-line text-sm text-ink-700">{campaign.body}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="text-base font-semibold text-ink-900">Verified hospitals</h2>
              <p className="mt-0.5 text-sm text-ink-500">Hospitals approved by administrators.</p>
            </div>
          </div>
          <div className="card-body">
            {hospitals.length === 0 ? (
              <EmptyState icon="building" title="No verified hospitals yet" />
            ) : (
              <ul className="space-y-2">
                {hospitals.map((hospital) => (
                  <li key={hospital.id} className="hover-lift animate-fade-up rounded-lg border border-slate-200 p-3">
                    <p className="text-sm font-semibold text-ink-900">{hospital.name}</p>
                    <p className="mt-1 text-xs text-ink-500">{hospital.address}</p>
                    {hospital.phone ? <p className="mt-1 text-xs text-ink-500">{hospital.phone}</p> : null}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="text-base font-semibold text-ink-900">Shareable requests</h2>
              <p className="mt-0.5 text-sm text-ink-500">Active requests you can share.</p>
            </div>
          </div>
          <div className="card-body">
            {requests.length === 0 ? (
              <EmptyState icon="drop" title="No active requests" />
            ) : (
              <ul className="space-y-2">
                {requests.map((request) => (
                  <li key={request.id} className="hover-lift animate-fade-up rounded-lg border border-slate-200 p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="pill-brand">{request.blood_group}</span>
                      <span className="text-xs text-ink-600">{request.component}</span>
                      <span className="text-xs text-ink-500">{request.urgency}</span>
                    </div>
                    <p className="mt-1 text-xs text-ink-500">
                      {request.hospital?.name ?? 'Hospital'}
                      {request.hospital?.address ? ` · ${request.hospital.address}` : ''}
                    </p>
                    <p className="mt-1 text-xs text-ink-600">Needed by {formatDateTime(request.required_by)}</p>
                    <Link to={`/requests/${request.id}`} className="mt-2 inline-block text-xs font-medium text-brand-700">
                      View request
                    </Link>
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
