import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { formatDateTime } from '../lib/format';
import type { Camp, Campaign } from '../lib/types';

export function AdminCommunityPage() {
  const [camps, setCamps] = useState<Camp[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [form, setForm] = useState({ title: '', body: '', category: 'awareness', status: 'PUBLISHED' });

  const load = useCallback(async () => {
    try {
      const [campResponse, campaignResponse] = await Promise.all([
        api.get<{ camps: Camp[] }>('/api/admin/camps'),
        api.get<{ campaigns: Campaign[] }>('/api/admin/campaigns'),
      ]);
      setCamps(campResponse.data.camps);
      setCampaigns(campaignResponse.data.campaigns);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function cancelCamp(campId: string) {
    setBusy(campId);
    setError('');
    setNotice('');
    try {
      await api.post(`/api/admin/camps/${campId}/cancel`);
      setNotice('Camp cancelled.');
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy('');
    }
  }

  async function createCampaign(event: React.FormEvent) {
    event.preventDefault();
    setBusy('campaign');
    setError('');
    setNotice('');
    try {
      await api.post('/api/admin/campaigns', form);
      setNotice('Campaign created.');
      setForm({ title: '', body: '', category: 'awareness', status: 'PUBLISHED' });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy('');
    }
  }

  async function deleteCampaign(id: string) {
    setBusy(id);
    setError('');
    setNotice('');
    try {
      await api.delete(`/api/admin/campaigns/${id}`);
      setNotice('Campaign removed.');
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
        eyebrow="Administrator"
        title="Community management"
        subtitle="Manage camps and awareness campaigns."
        actions={
          <Link to="/admin" className="btn-outline">
            Back
          </Link>
        }
      />
      {error ? <div className="mt-6"><Alert tone="error">{error}</Alert></div> : null}
      {notice ? <div className="mt-6"><Alert tone="success">{notice}</Alert></div> : null}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="card">
          <div className="card-head">
            <h2 className="text-base font-semibold text-ink-900">Camps</h2>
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
                      {formatDateTime(camp.starts_at)} · {camp.registered_count}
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

        <section className="card">
          <div className="card-head">
            <h2 className="text-base font-semibold text-ink-900">New campaign</h2>
          </div>
          <form className="card-body space-y-4" onSubmit={createCampaign}>
            <div>
              <label className="label" htmlFor="title">Title</label>
              <input id="title" className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
            </div>
            <div>
              <label className="label" htmlFor="body">Body</label>
              <textarea id="body" className="input min-h-[100px]" value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} required />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="category">Category</label>
                <input id="category" className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
              </div>
              <div>
                <label className="label" htmlFor="status">Status</label>
                <select id="status" className="input" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                  <option value="DRAFT">Draft</option>
                  <option value="PUBLISHED">Published</option>
                  <option value="ARCHIVED">Archived</option>
                </select>
              </div>
            </div>
            <button type="submit" className="btn-primary" disabled={busy === 'campaign'}>
              {busy === 'campaign' ? 'Creating…' : 'Create campaign'}
            </button>
          </form>
        </section>
      </div>

      <section className="card mt-6">
        <div className="card-head">
          <h2 className="text-base font-semibold text-ink-900">Campaigns</h2>
        </div>
        <div className="card-body">
          {campaigns.length === 0 ? (
            <EmptyState icon="consent" title="No campaigns yet" />
          ) : (
            <ul className="space-y-3">
              {campaigns.map((campaign) => (
                <li key={campaign.id} className="rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-ink-900">{campaign.title}</span>
                    <span className="pill-brand">{campaign.status}</span>
                  </div>
                  <p className="mt-2 whitespace-pre-line text-sm text-ink-700">{campaign.body}</p>
                  <button
                    type="button"
                    className="btn-ghost mt-3"
                    disabled={busy === campaign.id}
                    onClick={() => deleteCampaign(campaign.id)}
                  >
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </Layout>
  );
}
