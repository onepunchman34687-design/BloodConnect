import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { HospitalCard } from '../components/HospitalCard';
import { Layout } from '../components/Layout';
import { MapLegend } from '../components/MapLegend';
import { PageHeader } from '../components/PageHeader';
import { SectionHeading } from '../components/SectionHeading';
import { Skeleton } from '../components/Skeleton';
import { formatDateTime, humanComponent, statusLabel } from '../lib/format';
import { haversineKm } from '../lib/geo';
import { BLOOD_GROUPS, type MapHospital, type MapRequest } from '../lib/types';

const COMPONENTS = ['WHOLE_BLOOD', 'PACKED_RED_CELLS', 'PLATELETS', 'PLASMA'];
const URGENCIES = ['CRITICAL', 'URGENT', 'ROUTINE'];

type MapResponse = {
  requests: MapRequest[];
  hospitals: MapHospital[];
  privacy_note: string;
};

type ViewMode = 'map' | 'list';
type LocationState = 'idle' | 'loading' | 'ready' | 'denied' | 'unavailable' | 'unsupported';

function RequestCard({
  row,
  distanceKm,
  onShowDetails,
}: {
  row: MapRequest;
  distanceKm?: number | null;
  onShowDetails?: () => void;
}) {
  return (
    <li className="hover-lift animate-fade-up rounded-xl border border-slate-200 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="pill-brand">{row.blood_group}</span>
        <span className="text-xs text-ink-600">{humanComponent(row.component)}</span>
        <span className="text-xs text-ink-500">{row.urgency}</span>
      </div>
      <p className="mt-1 text-sm font-medium text-ink-900">{row.hospital.name}</p>
      <p className="mt-1 text-xs text-ink-500">{row.hospital.address}</p>
      <p className="mt-1 text-xs text-ink-500">Needed by {formatDateTime(row.required_by)}</p>
      {distanceKm != null ? (
        <p className="mt-1 text-xs text-ink-500">
          About {distanceKm.toFixed(1)} km from your approximate location. This is not medical
          compatibility.
        </p>
      ) : null}
      <div className="mt-2 flex flex-wrap items-center gap-3">
        {onShowDetails ? (
          <button type="button" className="text-xs font-medium text-brand-700" onClick={onShowDetails}>
            Show details
          </button>
        ) : null}
        <Link to={row.link} className="text-xs font-medium text-brand-700">
          View request
        </Link>
      </div>
    </li>
  );
}

export function RequestMapPage() {
  const [requests, setRequests] = useState<MapRequest[]>([]);
  const [hospitals, setHospitals] = useState<MapHospital[]>([]);
  const [privacyNote, setPrivacyNote] = useState('');
  const [filters, setFilters] = useState({ blood_group: '', component: '', urgency: '' });
  const [selected, setSelected] = useState<{ type: 'request' | 'hospital'; id: string } | null>(null);
  const [view, setView] = useState<ViewMode>('map');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [userLocation, setUserLocation] = useState<{ latitude: number; longitude: number } | null>(
    null,
  );
  const [locationState, setLocationState] = useState<LocationState>('idle');
  const [compact, setCompact] = useState(() =>
    typeof window !== 'undefined' ? window.matchMedia('(max-width: 640px)').matches : false,
  );

  useEffect(() => {
    const media = window.matchMedia('(max-width: 640px)');
    const update = () => setCompact(window.innerWidth <= 640);
    media.addEventListener('change', update);
    window.addEventListener('resize', update);
    return () => {
      media.removeEventListener('change', update);
      window.removeEventListener('resize', update);
    };
  }, []);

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

  function requestLocation() {
    if (!('geolocation' in navigator)) {
      setLocationState('unsupported');
      return;
    }
    setLocationState('loading');
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setUserLocation({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        });
        setLocationState('ready');
      },
      (geoError) => {
        if (geoError.code === geoError.PERMISSION_DENIED) {
          setLocationState('denied');
        } else {
          setLocationState('unavailable');
        }
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    );
  }

  function clearLocation() {
    setUserLocation(null);
    setLocationState('idle');
  }

  const distanceFor = (lat: number | null, lon: number | null) => {
    if (!userLocation || lat == null || lon == null) return null;
    return haversineKm(userLocation.latitude, userLocation.longitude, lat, lon);
  };

  const hospitalRows = useMemo(
    () =>
      hospitals
        .map((row) => ({
          ...row,
          distanceKm:
            userLocation && row.latitude != null && row.longitude != null
              ? haversineKm(userLocation.latitude, userLocation.longitude, row.latitude, row.longitude)
              : null,
        }))
        .sort((a, b) => {
          if (a.distanceKm == null && b.distanceKm == null) return 0;
          if (a.distanceKm == null) return 1;
          if (b.distanceKm == null) return -1;
          return a.distanceKm - b.distanceKm;
        }),
    [hospitals, userLocation],
  );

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

  const width = compact ? 360 : 760;
  const height = compact ? 300 : 460;
  const pad = compact ? 24 : 44;
  const hitRadius = compact ? 22 : 16;
  const project = (lat: number, lon: number) => {
    if (!bounds) return { x: width / 2, y: height / 2 };
    const x = pad + ((lon - bounds.lonMin) / (bounds.lonMax - bounds.lonMin)) * (width - pad * 2);
    const y = height - pad - ((lat - bounds.latMin) / (bounds.latMax - bounds.latMin)) * (height - pad * 2);
    return { x, y };
  };

  const selectedRequest =
    selected?.type === 'request' ? requests.find((row) => row.id === selected.id) : null;
  const selectedHospital =
    selected?.type === 'hospital' ? hospitals.find((row) => row.id === selected.id) : null;
  const mapSummary = `${requests.length} active ${requests.length === 1 ? 'request' : 'requests'} · ${hospitals.length} verified ${hospitals.length === 1 ? 'hospital' : 'hospitals'}`;
  const selectByKey = (event: React.KeyboardEvent, type: 'request' | 'hospital', id: string) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      setSelected({ type, id });
    }
  };

  return (
    <Layout>
      <PageHeader
        eyebrow="Geographic discovery"
        title="Blood request map"
        subtitle="See verified hospitals and active blood requests by approximate location. Use the list view for a text alternative."
        actions={
          <Link to="/community" className="btn-outline">
            Community
          </Link>
        }
      />

      <div className="mt-6 space-y-3">
        {error ? (
          <Alert tone="error" title="Could not load map data">
            <p>{error}</p>
            <div className="mt-2">
              <button type="button" className="btn-outline" onClick={() => void load()}>
                Try again
              </button>
            </div>
          </Alert>
        ) : null}
      </div>

      <section className="card mt-6 animate-fade-up" aria-labelledby="map-filters-heading">
        <div className="card-head">
          <SectionHeading
            id="map-filters-heading"
            level={3}
            title="Filter requests"
            description="Filters affect active requests only. Verified hospitals are always shown."
          />
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Display mode">
            <button
              type="button"
              className={view === 'map' ? 'btn-primary' : 'btn-outline'}
              aria-pressed={view === 'map'}
              onClick={() => setView('map')}
            >
              Map view
            </button>
            <button
              type="button"
              className={view === 'list' ? 'btn-primary' : 'btn-outline'}
              aria-pressed={view === 'list'}
              onClick={() => setView('list')}
            >
              List view
            </button>
          </div>
        </div>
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
                  <option key={urgency} value={urgency}>{urgency.charAt(0) + urgency.slice(1).toLowerCase()}</option>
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

      <section className="card mt-4" aria-labelledby="map-location-heading">
        <div className="card-head">
          <SectionHeading
            id="map-location-heading"
            level={3}
            title="Optional distance from your approximate location"
            description="BloodConnect does not request your browser location automatically."
          />
        </div>
        <div className="card-body space-y-3">
          <p className="text-xs leading-relaxed text-ink-500">
            Your browser asks for permission only when you choose the button below. Your coordinates
            stay in this browser and are not sent to BloodConnect, not stored and not shown on the
            map. Distance is a straight-line estimate, not travel distance, radius eligibility or
            medical compatibility.
          </p>
          <div className="flex flex-wrap gap-2">
            {userLocation ? (
              <button type="button" className="btn-outline" onClick={clearLocation}>
                Clear my location
              </button>
            ) : (
              <button
                type="button"
                className="btn-primary"
                disabled={locationState === 'loading'}
                onClick={requestLocation}
              >
                {locationState === 'loading'
                  ? 'Checking location…'
                  : 'Use my approximate location for distance'}
              </button>
            )}
          </div>
          {locationState === 'denied' ? (
            <Alert tone="warn" title="Location permission denied">
              <p>
                You can still use the map and list. Allow location in your browser settings if you
                want to try again.
              </p>
            </Alert>
          ) : null}
          {locationState === 'unavailable' ? (
            <Alert tone="warn" title="Location unavailable">
              <p>
                Your browser could not provide a location right now. You can still use the map and
                list without distance.
              </p>
            </Alert>
          ) : null}
          {locationState === 'unsupported' ? (
            <Alert tone="warn" title="Location not supported">
              <p>
                This browser does not support location access. You can still use the map and list.
              </p>
            </Alert>
          ) : null}
          {locationState === 'ready' ? (
            <p className="text-xs text-ink-600">
              Distances are approximate and shown only on this device.
            </p>
          ) : null}
        </div>
      </section>

      {view === 'map' ? (
        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <section className="card overflow-hidden lg:col-span-2" aria-labelledby="map-heading">
            <div className="card-head">
              <div>
                <SectionHeading id="map-heading" level={3} title="Approximate map" description={mapSummary} />
              </div>
              <MapLegend />
            </div>
            <div className="relative bg-slate-50 p-3">
              {loading ? (
                <div className="grid min-h-[360px] place-items-center p-6">
                  <Skeleton lines={6} />
                </div>
              ) : error && !bounds ? (
                <div className="grid min-h-[360px] place-items-center p-6 text-center text-sm text-ink-500">
                  Map data is unavailable. Use “Try again” above.
                </div>
              ) : !bounds ? (
                <div className="p-6">
                  <EmptyState
                    icon="building"
                    title="No mapped hospital location yet"
                    hint="Verified hospitals without map coordinates still appear in the list view. No external map tiles or API keys are used."
                  />
                </div>
              ) : (
                <svg
                  viewBox={`0 0 ${width} ${height}`}
                  className="h-auto w-full rounded-xl border border-slate-200 bg-white shadow-inner"
                  role="img"
                  aria-label="Approximate map of verified hospitals and active blood requests. Use list view for a text alternative."
                  aria-describedby="map-privacy-note"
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
                        className="cursor-pointer outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                        tabIndex={0}
                        role="button"
                        aria-label={`Hospital ${row.name}`}
                        onClick={() => setSelected({ type: 'hospital', id: row.id })}
                        onKeyDown={(event) => selectByKey(event, 'hospital', row.id)}
                      >
                        <circle cx={point.x} cy={point.y} r={hitRadius} fill="transparent" />
                        <circle cx={point.x} cy={point.y} r={active ? 10 : 8} fill="rgb(16 185 129)" stroke="white" strokeWidth="2" />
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
                        className="cursor-pointer outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                        tabIndex={0}
                        role="button"
                        aria-label={`Blood request ${row.blood_group} ${humanComponent(row.component)} at ${row.hospital.name}`}
                        onClick={() => setSelected({ type: 'request', id: row.id })}
                        onKeyDown={(event) => selectByKey(event, 'request', row.id)}
                      >
                        <circle cx={point.x} cy={point.y} r={hitRadius} fill="transparent" />
                        <circle cx={point.x} cy={point.y} r={active ? 15 : 12} fill="rgb(190 18 60)" opacity="0.18" className="animate-pulse-soft" />
                        <circle cx={point.x} cy={point.y} r={active ? 10 : 8} fill="rgb(190 18 60)" stroke="white" strokeWidth="2" />
                        <title>{row.blood_group} · {humanComponent(row.component)} · {row.hospital.name}</title>
                      </g>
                    );
                  })}
                </svg>
              )}
            </div>
            <div
              id="map-privacy-note"
              className="border-t border-slate-100 px-5 py-3 text-xs leading-relaxed text-ink-500 sm:px-6"
            >
              {privacyNote ? <p>{privacyNote}</p> : null}
              <p className="mt-1">
                This is a self-contained approximate diagram. No external map tiles or API key are
                used, so there is no tile-provider failure state. Use the list view for a text
                alternative.
              </p>
            </div>
          </section>

          <section className="card self-start animate-fade-up" aria-labelledby="map-details-heading">
            <div className="card-head">
              <SectionHeading id="map-details-heading" level={3} title="Details" />
            </div>
            <div className="card-body" aria-live="polite">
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
                  <p className="mt-2 text-xs text-ink-500">
                    Marker position is approximate. Contact the hospital directly about donation
                    timing and screening.
                  </p>
                </div>
              ) : (
                <p className="text-sm text-ink-500">Tap a marker or choose an active request below to see details.</p>
              )}
            </div>
          </section>
        </div>
      ) : (
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <section className="card" aria-labelledby="list-hospitals-heading">
            <div className="card-head">
              <SectionHeading
                id="list-hospitals-heading"
                level={3}
                title="Verified hospitals"
                description={`${hospitals.length} verified ${hospitals.length === 1 ? 'hospital' : 'hospitals'} with public details.`}
              />
              <MapLegend />
            </div>
            <div className="card-body">
              {loading ? (
                <Skeleton lines={5} />
              ) : error && hospitals.length === 0 ? (
                <EmptyState
                  icon="info"
                  title="Hospital list unavailable"
                  hint="Use “Try again” above to reload map data."
                />
              ) : hospitals.length === 0 ? (
                <EmptyState
                  icon="building"
                  title="No verified hospitals yet"
                  hint="Approved hospitals will appear here. Administrator approval is not a clinical endorsement."
                />
              ) : (
                <ul className="space-y-3">
                  {hospitalRows.map((hospital) => (
                    <li key={hospital.id}>
                      <HospitalCard hospital={hospital} distanceKm={hospital.distanceKm} />
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="card" aria-labelledby="list-requests-heading">
            <div className="card-head">
              <SectionHeading
                id="list-requests-heading"
                level={3}
                title="Active requests"
                description={`${requests.length} active ${requests.length === 1 ? 'request' : 'requests'} matching the selected filters.`}
              />
            </div>
            <div className="card-body">
              {loading ? (
                <Skeleton lines={5} />
              ) : error && requests.length === 0 ? (
                <EmptyState
                  icon="info"
                  title="Request list unavailable"
                  hint="Use “Try again” above to reload map data."
                />
              ) : requests.length === 0 ? (
                <EmptyState
                  icon="drop"
                  title="No matching active requests"
                  hint="No active request matches these filters. Clear filters or check again later."
                />
              ) : (
                <ul className="space-y-3">
                  {requests.map((row) => (
                    <RequestCard
                      key={row.id}
                      row={row}
                      distanceKm={distanceFor(row.hospital.latitude, row.hospital.longitude)}
                    />
                  ))}
                </ul>
              )}
            </div>
          </section>
        </div>
      )}

      {view === 'map' ? (
        <section className="card mt-6" aria-labelledby="active-requests-heading">
          <div className="card-head">
            <SectionHeading id="active-requests-heading" level={3} title="Active requests" />
          </div>
          <div className="card-body">
            {loading ? (
              <Skeleton lines={4} />
            ) : requests.length === 0 ? (
              <EmptyState
                icon="drop"
                title="No matching active requests"
                hint="No active request matches these filters. Clear filters or check again later."
              />
            ) : (
              <ul className="grid gap-3 sm:grid-cols-2">
                {requests.map((row) => (
                  <RequestCard
                    key={row.id}
                    row={row}
                    onShowDetails={() => setSelected({ type: 'request', id: row.id })}
                  />
                ))}
              </ul>
            )}
          </div>
        </section>
      ) : null}
    </Layout>
  );
}
