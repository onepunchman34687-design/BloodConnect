import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { HospitalCard } from '../components/HospitalCard';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { SectionHeading } from '../components/SectionHeading';
import { Skeleton } from '../components/Skeleton';
import { StatCard } from '../components/StatCard';
import {
  COMMUNITY_GUIDELINES,
  HOSPITAL_VERIFICATION_POINTS,
  PARTICIPATION_WAYS,
  REPORTING_GUIDANCE,
} from '../content/community';
import { useAuth } from '../context/AuthContext';
import { downloadCampCalendar } from '../lib/calendar';
import { formatDateTime } from '../lib/format';
import type {
  Camp,
  Campaign,
  CommunityHospital,
  CommunityOverview,
  ShareableRequest,
} from '../lib/types';

export function CommunityPage() {
  const { user } = useAuth();
  const [camps, setCamps] = useState<Camp[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [hospitals, setHospitals] = useState<CommunityHospital[]>([]);
  const [requests, setRequests] = useState<ShareableRequest[]>([]);
  const [overview, setOverview] = useState<CommunityOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [showAllHospitals, setShowAllHospitals] = useState(false);

  const load = useCallback(async () => {
    try {
      const [overviewResponse, campResponse, campaignResponse, hospitalResponse, requestResponse] =
        await Promise.all([
          api.get<CommunityOverview>('/api/community/overview'),
          api.get<{ camps: Camp[] }>('/api/community/camps'),
          api.get<{ campaigns: Campaign[] }>('/api/community/campaigns'),
          api.get<{ hospitals: CommunityHospital[] }>('/api/community/hospitals'),
          api.get<{ requests: ShareableRequest[] }>('/api/community/requests/shareable'),
        ]);
      setOverview(overviewResponse.data);
      setCamps(campResponse.data.camps);
      setCampaigns(campaignResponse.data.campaigns);
      setHospitals(hospitalResponse.data.hospitals);
      setRequests(requestResponse.data.requests);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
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

  const visibleHospitals = showAllHospitals ? hospitals : hospitals.slice(0, 6);

  const hasActivity =
    overview != null &&
    (overview.verified_hospitals > 0 ||
      overview.active_requests > 0 ||
      overview.upcoming_camps > 0 ||
      overview.published_campaigns > 0);

  return (
    <Layout>
      <PageHeader
        eyebrow="Community"
        title="Donation camps and community"
        subtitle="Community guidelines, ways to participate, verified hospitals, camps and shareable requests. Donor contact details are never shown publicly."
      />

      <div className="mt-6 space-y-3">
        {error ? <Alert tone="error">{error}</Alert> : null}
        {notice ? <Alert tone="success">{notice}</Alert> : null}
        <Alert tone="info" title="No public chat or social feed">
          <p>
            This version has no public messaging, chat or social feed. Use the verified hospital
            contact details and the participation paths below instead of sharing personal details
            publicly.
          </p>
        </Alert>
      </div>

      <section className="mt-6" aria-labelledby="community-overview-heading">
        <SectionHeading
          id="community-overview-heading"
          eyebrow="At a glance"
          title="Community activity"
          description="Aggregate counts from this deployment only. No donor, patient or contact details are shown."
        />
        {loading ? (
          <div className="mt-3">
            <Skeleton lines={2} />
          </div>
        ) : overview ? (
          <>
            <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard
                label="Verified hospitals"
                value={overview.verified_hospitals}
                tone="green"
                hint="Approved by administrators"
              />
              <StatCard
                label="Active requests"
                value={overview.active_requests}
                tone="brand"
                hint="Not yet final"
              />
              <StatCard
                label="Upcoming / ongoing camps"
                value={overview.upcoming_camps}
                tone="amber"
                hint="Not cancelled and not ended"
              />
              <StatCard
                label="Published campaigns"
                value={overview.published_campaigns}
                tone="slate"
                hint="Awareness material"
              />
            </div>
            {hasActivity ? (
              <p className="mt-2 text-xs leading-relaxed text-ink-500">{overview.note}</p>
            ) : (
              <div className="mt-3">
                <EmptyState
                  icon="info"
                  title="No community activity yet"
                  hint="Verified hospitals, active requests, camps and published campaigns will appear here when they are available."
                />
              </div>
            )}
          </>
        ) : null}
      </section>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <section className="card" aria-labelledby="community-guidelines-heading">
          <div className="card-head">
            <SectionHeading
              id="community-guidelines-heading"
              level={3}
              title="Community guidelines"
              description="Respect, consent, privacy and accurate information."
            />
          </div>
          <div className="card-body">
            <ul className="space-y-3">
              {COMMUNITY_GUIDELINES.map((item) => (
                <li key={item.title}>
                  <p className="text-sm font-semibold text-ink-900">{item.title}</p>
                  <p className="mt-0.5 text-sm leading-relaxed text-ink-600">{item.body}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="card" aria-labelledby="participation-heading">
          <div className="card-head">
            <SectionHeading
              id="participation-heading"
              level={3}
              title="Ways to participate"
              description="Small, safe actions that help without exposing private data."
            />
          </div>
          <div className="card-body">
            <ul className="space-y-3">
              {PARTICIPATION_WAYS.map((item) => (
                <li key={item.title}>
                  <p className="text-sm font-semibold text-ink-900">{item.title}</p>
                  <p className="mt-0.5 text-sm leading-relaxed text-ink-600">{item.body}</p>
                </li>
              ))}
            </ul>
            <div className="mt-4 flex flex-wrap gap-2">
              {user?.role === 'DONOR' ? (
                <Link to="/donor" className="btn-outline">
                  Open donor dashboard
                </Link>
              ) : user?.role === 'HOSPITAL' ? (
                <Link to="/hospital" className="btn-outline">
                  Open hospital dashboard
                </Link>
              ) : (
                <Link to="/register" className="btn-outline">
                  Create an account
                </Link>
              )}
              <Link to="/awareness" className="btn-outline">
                Awareness centre
              </Link>
            </div>
          </div>
        </section>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <section className="card" aria-labelledby="verification-heading">
          <div className="card-head">
            <SectionHeading
              id="verification-heading"
              level={3}
              title="Hospital verification"
              description="What approval means on BloodConnect."
            />
          </div>
          <div className="card-body">
            <ul className="space-y-2 text-sm leading-relaxed text-ink-700">
              {HOSPITAL_VERIFICATION_POINTS.map((item) => (
                <li key={item} className="flex gap-2">
                  <span
                    className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500"
                    aria-hidden="true"
                  />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="card" aria-labelledby="reporting-heading">
          <div className="card-head">
            <SectionHeading
              id="reporting-heading"
              level={3}
              title="Reporting concerns"
              description="A public reporting form is not available in this version."
            />
          </div>
          <div className="card-body">
            <ul className="space-y-2 text-sm leading-relaxed text-ink-700">
              {REPORTING_GUIDANCE.map((item) => (
                <li key={item} className="flex gap-2">
                  <span
                    className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-500"
                    aria-hidden="true"
                  />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="card self-start" aria-labelledby="camps-heading">
          <div className="card-head">
            <SectionHeading
              id="camps-heading"
              level={3}
              title="Donation camps"
              description="Upcoming and ongoing camps published by verified hospitals."
            />
          </div>
          <div className="card-body">
            {loading ? (
              <Skeleton lines={4} />
            ) : camps.length === 0 ? (
              <EmptyState
                icon="building"
                title="No camps yet"
                hint="Verified hospitals can create donation camps. Check back later."
              />
            ) : (
              <ul className="space-y-3">
                {camps.map((camp) => (
                  <li key={camp.id} className="hover-lift animate-fade-up rounded-xl border border-slate-200 p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-ink-900">{camp.title}</span>
                      <span className="pill-brand">{camp.status}</span>
                      {camp.registered ? (
                        <span className="text-xs font-medium text-emerald-700">Registered</span>
                      ) : null}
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
                    {(camp.starts_at && camp.status !== 'CANCELLED') || user?.role === 'DONOR' ? (
                      <div className="mt-3 flex flex-wrap gap-2">
                        {camp.starts_at && camp.status !== 'CANCELLED' ? (
                          <button
                            type="button"
                            className="btn-outline px-3 text-sm"
                            onClick={() => downloadCampCalendar(camp)}
                          >
                            Add to calendar
                          </button>
                        ) : null}
                        {user?.role === 'DONOR' ? (
                          camp.registered ? (
                            <button
                              type="button"
                              className="btn-ghost px-3 text-sm"
                              disabled={busy === camp.id}
                              onClick={() => cancel(camp.id)}
                            >
                              Cancel registration
                            </button>
                          ) : (
                            <button
                              type="button"
                              className="btn-primary px-3 text-sm"
                              disabled={busy === camp.id || camp.status !== 'UPCOMING'}
                              onClick={() => register(camp.id)}
                            >
                              Register
                            </button>
                          )
                        ) : null}
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className="card self-start" aria-labelledby="campaigns-heading">
          <div className="card-head">
            <SectionHeading
              id="campaigns-heading"
              level={3}
              title="Awareness campaigns"
              description="Published campaigns from this deployment."
            />
          </div>
          <div className="card-body">
            {loading ? (
              <Skeleton lines={4} />
            ) : campaigns.length === 0 ? (
              <EmptyState
                icon="consent"
                title="No campaigns yet"
                hint="An administrator can publish an awareness campaign."
              />
            ) : (
              <ul className="space-y-3">
                {campaigns.map((campaign) => (
                  <li key={campaign.id} className="hover-lift animate-fade-up rounded-xl border border-slate-200 p-4">
                    <p className="text-sm font-semibold text-ink-900">{campaign.title}</p>
                    <p className="mt-1 text-xs text-ink-500">{campaign.category}</p>
                    {campaign.starts_at || campaign.ends_at ? (
                      <p className="mt-1 text-xs text-ink-500">
                        {formatDateTime(campaign.starts_at)} to {formatDateTime(campaign.ends_at)}
                      </p>
                    ) : null}
                    <p className="mt-2 whitespace-pre-line text-sm text-ink-700">{campaign.body}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className="card self-start" aria-labelledby="community-hospitals-heading">
          <div className="card-head">
            <SectionHeading
              id="community-hospitals-heading"
              level={3}
              title="Verified hospitals"
              description="Hospitals approved by administrators. Approval is not a clinical endorsement."
            />
          </div>
          <div className="card-body">
            {loading ? (
              <Skeleton lines={4} />
            ) : hospitals.length === 0 ? (
              <EmptyState
                icon="building"
                title="No verified hospitals yet"
                hint="Approved hospitals will appear here and on the map."
              />
            ) : (
              <>
                <ul className="space-y-3">
                  {visibleHospitals.map((hospital) => (
                    <li key={hospital.id} className="hover-lift animate-fade-up">
                      <HospitalCard hospital={hospital} />
                    </li>
                  ))}
                </ul>
                {hospitals.length > 6 ? (
                  <div className="mt-4">
                    <button
                      type="button"
                      className="btn-outline"
                      aria-expanded={showAllHospitals}
                      onClick={() => setShowAllHospitals((current) => !current)}
                    >
                      {showAllHospitals ? 'Show fewer hospitals' : `Show all ${hospitals.length} hospitals`}
                    </button>
                  </div>
                ) : null}
              </>
            )}
          </div>
        </section>

        <section className="card self-start" aria-labelledby="shareable-requests-heading">
          <div className="card-head">
            <SectionHeading
              id="shareable-requests-heading"
              level={3}
              title="Shareable requests"
              description="Active requests that can be shared without patient details."
            />
          </div>
          <div className="card-body">
            {loading ? (
              <Skeleton lines={4} />
            ) : requests.length === 0 ? (
              <EmptyState
                icon="drop"
                title="No active requests"
                hint="Active shareable requests will appear here. Check the map for verified hospitals."
              />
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
