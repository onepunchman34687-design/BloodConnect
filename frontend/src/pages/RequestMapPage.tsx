import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { formatDateTime, humanComponent, statusLabel } from '../lib/format';
import { BLOOD_GROUPS, type MapHospital, type MapRequest } from '../lib/types';

const COMPONENTS = ['WHOLE_BLOOD', 'PACKED_RED_CELLS', 'PLATELETS', 'PLASMA'];
const URGENCIES = ['CRITICAL', 'URGENT', 'ROUTINE'];

type MapResponse = {
  requests: MapRequest[];
  hospitals: MapHospital[];
  privacy_note: string;
};

export function RequestMapPage() {
  const [requests, setRequests] = useState<MapRequest[]>([]);
  const [hospitals, setHospitals] = useState<MapHospital[]>([]);
  const [privacyNote, setPrivacyNote] = useState('');
  const [filters, setFilters] = useState({ blood_group: '', component: '', urgency: '' });
  const [selected, setSelected] = useState<{ type: 'request' | 'hospital'; id: string } | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (filters.blood_group) params.set('blood_group', filters.blood_group);
      if (filters.component) params.set('component', filters.component);
      if (filters.urgency) params.set('urgency', filters.urgency);
      const response = await api.get<MapResponse>(`/api/community/request-map?${params.toString()}`);
      setRequests(response.data.requests);
      setHospitals(response.data.hospitals);
      setPrivacyNote(response.data.privacy_note);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    void load();
  }, [load]);

  const bounds = useMemo(() => {
    const points = [
      ...hospitals
        .filter((row) => row.latitude != null && row.longitude != null)
        .map((row) => ({ lat: row.latitude as number, lon: row.longitude as number })),
      ...requests.map((row) => ({ lat: row.hospital.latitude, lon: row.hospital.longitude })),
    ];
    if (points.length === 0) return null;
    const lats = points.map((point) => point.lat);
    const lons = points.map((point) => point.lon);
    const latMin = Math.min(...lats);
    const latMax = Math.max(...lats);
    const lonMin = Math.min(...lons);
    const lonMax = Math.max(...lons);
    const latPad = Math.max((latMax - latMin) * 0.15, 0.02);
    const lonPad = Math.max((lonMax - lonMin) * 0.15, 0.02);
    return {
      latMin: latMin - latPad,
      latMax: latMax + latPad,
      lonMin: lonMin - lonPad,
      lonMax: lonMax + lonPad,
    };
  }, [hospitals, requests]);

  const width = 760;
  const height = 460;
  const project = (lat: number, lon: number) => {
    if (!bounds) return { x: width / 2, y: height / 2 };
    const x = 44 + ((lon - bounds.lonMin) / (bounds.lonMax - bounds.lonMin)) * (width - 88);
    const y = height - 44 - ((lat - bounds.latMin) / (bounds.latMax - bounds.latMin)) * (height - 88);
    return { x, y };
  };

  const selectedRequest = selected?.type === 'request' ? requests.find((row) => row.id === selected.id) : null;
  const selectedHospital = selected?.type === 'hospital' ? hospitals.find((row) => row.id === selected.id) : null;

  return (
    <Layout>
      <PageHeader
        eyebrow="Geographic discovery"
        title="Blood request map"
        subtitle="See verified hospitals and active blood requests by approximate location."
        actions={
          <Link to="/community" className="btn-outline">
            Community
          </Link>
        }
      />
      {error ? <div className="mt-6"><Alert tone="error">{error}</Alert></div> : null}

      <section className="card mt-6 animate-fade-up">
        <div className="card-body">
          <div className="grid gap-3 sm:grid-cols-4">
            <div>
              <label className="label" htmlFor="map-group">Blood group</label>
              <select
                id="map-group"
                className="input"
                value={filters.blood_group}
                onChange={(event) => setFilters({ ...filters, blood_group: event.target.value })}
              >
                <option value="">Any group</option>
                {BLOOD_GROUPS.map((group) => (
                  <option key={group} value={group}>{group}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="map-component">Component</label>
              <select
                id="map-component"
                className="input"
                value={filters.component}
                onChange={(event) => setFilters({ ...filters, component: event.target.value })}
              >
                <option value="">Any component</option>
                {COMPONENTS.map((component) => (
                  <option key={component} value={component}>{humanComponent(component)}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="map-urgency">Urgency</label>
              <select
                id="map-urgency"
                className="input"
                value={filters.urgency}
                onChange={(event) => setFilters({ ...filters, urgency: event.target.value })}
              >
                <option value="">Any urgency</option>
                {URGENCIES.map((urgency) => (
                  <option key={urgency} value={urgency}>{urgency}</option>
                ))}
              </select>
            </div>
            <div className="flex items-end">
              <button
                type="button"
                className="btn-outline w-full"
                onClick={() => setFilters({ blood_group: '', component: '', urgency: '' })}
              >
                Clear filters
              </button>
            </div>
          </div>
        </div>
      </section>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <section className="card overflow-hidden lg:col-span-2">
          <div className="card-head">
            <div>
              <h2 className="text-base font-semibold text-ink-900">Approximate map</h2>
              <p className="mt-0.5 text-sm text-ink-500">
                {requests.length} active request{requests.length === 1 ? '' : 's'} · {hospitals.length} verified hospital{hospitals.length === 1 ? '' : 's'}
              </p>
            </div>
            <div className="flex items-center gap-3 text-xs text-ink-500">
              <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Hospital</span>
              <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-brand-700" /> Request</span>
            </div>
          </div>
          <div className="relative bg-slate-50 p-3">
            {loading && !bounds ? (
              <div className="grid h-[360px] place-items-center text-sm text-ink-500">Loading map…</div>
            ) : !bounds ? (
              <div className="grid h-[360px] place-items-center text-sm text-ink-500">
                No mapped hospital location yet.
              </div>
            ) : (
              <svg
                viewBox={`0 0 ${width} ${height}`}
                className="h-auto w-full rounded-xl border border-slate-200 bg-white shadow-inner"
                role="img"
                aria-label="Map of verified hospitals and active blood requests"
              >
                <defs>
                  <pattern id="map-grid" width="38" height="38" patternUnits="userSpaceOnUse">
                    <path d="M 38 0 L 0 0 0 38" fill="none" stroke="rgb(226 232 240)" strokeWidth="1" />
                  </pattern>
                  <radialGradient id="map-fade" cx="50%" cy="50%" r="65%">
                    <stop offset="0%" stopColor="rgb(254 242 242)" />
                    <stop offset="100%" stopColor="rgb(255 255 255)" />
                  </radialGradient>
                </defs>
                <rect width={width} height={height} fill="url(#map-fade)" />
                <rect width={width} height={height} fill="url(#map-grid)" opacity="0.8" />
                {hospitals.filter((row) => row.latitude != null && row.longitude != null).map((row) => {
                  const point = project(row.latitude as number, row.longitude as number);
                  const active = selected?.type === 'hospital' && selected.id === row.id;
                  return (
                    <g
                      key={`hospital-${row.id}`}
                      className="cursor-pointer"
                      onClick={() => setSelected({ type: 'hospital', id: row.id })}
                    >
                      <circle cx={point.x} cy={point.y} r={active ? 10 : 7} fill="rgb(16 185 129)" stroke="white" strokeWidth="2" />
                      <title>{row.name}</title>
                    </g>
                  );
                })}
                {requests.map((row) => {
                  const point = project(row.hospital.latitude, row.hospital.longitude);
                  const active = selected?.type === 'request' && selected.id === row.id;
                  return (
                    <g
                      key={`request-${row.id}`}
                      className="cursor-pointer"
                      onClick={() => setSelected({ type: 'request', id: row.id })}
                    >
                      <circle cx={point.x} cy={point.y} r={active ? 15 : 11} fill="rgb(190 18 60)" opacity="0.18" className="animate-pulse-soft" />
                      <circle cx={point.x} cy={point.y} r={active ? 9 : 7} fill="rgb(190 18 60)" stroke="white" strokeWidth="2" />
                      <title>{row.blood_group} · {humanComponent(row.component)} · {row.hospital.name}</title>
                    </g>
                  );
                })}
              </svg>
            )}
          </div>
          {privacyNote ? (
            <div className="border-t border-slate-100 px-5 py-3 text-xs leading-relaxed text-ink-500 sm:px-6">
              {privacyNote}
            </div>
          ) : null}
        </section>

        <section className="card self-start animate-fade-up">
          <div className="card-head">
            <h2 className="text-base font-semibold text-ink-900">Details</h2>
          </div>
          <div className="card-body">
            {selectedRequest ? (
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="pill-brand">{selectedRequest.blood_group}</span>
                  <span className="text-sm font-medium text-ink-900">{humanComponent(selectedRequest.component)}</span>
                  <span className="text-xs text-ink-500">{selectedRequest.urgency}</span>
                </div>
                <p className="mt-2 text-sm text-ink-700">{selectedRequest.hospital.name}</p>
                <p className="mt-1 text-xs text-ink-500">{selectedRequest.hospital.address}</p>
                <p className="mt-1 text-xs text-ink-500">Needed by {formatDateTime(selectedRequest.required_by)}</p>
                <p className="mt-1 text-xs text-ink-500">Status: {statusLabel(selectedRequest.status)}</p>
                <Link to={selectedRequest.link} className="btn-primary mt-4">View request</Link>
              </div>
            ) : selectedHospital ? (
              <div>
                <p className="text-sm font-semibold text-ink-900">{selectedHospital.name}</p>
                <p className="mt-1 text-xs text-ink-500">{selectedHospital.address}</p>
                {selectedHospital.phone ? <p className="mt-1 text-xs text-ink-500">{selectedHospital.phone}</p> : null}
                <p className="mt-2 text-xs text-ink-600">
                  {[selectedHospital.blood_bank_floor, selectedHospital.blood_bank_room, selectedHospital.blood_bank_bed]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
                <p className="mt-1 text-xs text-ink-600">
                  {selectedHospital.donation_open_time && selectedHospital.donation_close_time
                    ? `${selectedHospital.donation_days || 'Open'} ${selectedHospital.donation_open_time}–${selectedHospital.donation_close_time}`
                    : 'Call the hospital for the donation time.'}
                </p>
              </div>
            ) : (
              <p className="text-sm text-ink-500">Select a marker to see details.</p>
            )}
          </div>
        </section>
      </div>

      <section className="card mt-6">
        <div className="card-head">
          <h2 className="text-base font-semibold text-ink-900">Active requests</h2>
        </div>
        <div className="card-body">
          {requests.length === 0 ? (
            <p className="text-sm text-ink-500">No active request matches these filters.</p>
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2">
              {requests.map((row) => (
                <li key={row.id} className="hover-lift animate-fade-up rounded-xl border border-slate-200 p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="pill-brand">{row.blood_group}</span>
                    <span className="text-xs text-ink-600">{humanComponent(row.component)}</span>
                    <span className="text-xs text-ink-500">{row.urgency}</span>
                  </div>
                  <p className="mt-1 text-sm font-medium text-ink-900">{row.hospital.name}</p>
                  <p className="mt-1 text-xs text-ink-500">{row.hospital.address}</p>
                  <p className="mt-1 text-xs text-ink-500">Needed by {formatDateTime(row.required_by)}</p>
                  <Link to={row.link} className="mt-2 inline-block text-xs font-medium text-brand-700">View request</Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </Layout>
  );
}
