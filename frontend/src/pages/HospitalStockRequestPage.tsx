import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { Skeleton } from '../components/Skeleton';
import type { Hospital, OtherHospitalStock } from '../lib/types';

const STOCK_GROUPS = ['O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-'] as const;

export function HospitalStockRequestPage() {
  const { hospitalId } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const requestedGroup = searchParams.get('group') ?? '';
  const [hospital, setHospital] = useState<Hospital | null>(null);
  const [supplier, setSupplier] = useState<OtherHospitalStock | null>(null);
  const [bloodGroup, setBloodGroup] = useState('');
  const [units, setUnits] = useState('1');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    try {
      const [profileResponse, hospitalsResponse] = await Promise.all([
        api.get<{ hospital: Hospital; can_create_requests: boolean }>('/api/hospital/profile'),
        api.get<{ hospitals: OtherHospitalStock[] }>('/api/hospital/blood-stock/hospitals'),
      ]);
      setHospital(profileResponse.data.hospital);
      const match =
        hospitalsResponse.data.hospitals.find((row) => row.id === hospitalId) ?? null;
      setSupplier(match);
      if (
        match &&
        (STOCK_GROUPS as readonly string[]).includes(requestedGroup) &&
        (match.stock[requestedGroup] ?? 0) > 0
      ) {
        setBloodGroup(requestedGroup);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoaded(true);
    }
  }, [hospitalId, requestedGroup]);

  useEffect(() => {
    void load();
  }, [load]);

  const available = useMemo(
    () => (bloodGroup && supplier ? supplier.stock[bloodGroup] ?? 0 : 0),
    [bloodGroup, supplier],
  );
  const canRequest = hospital?.status === 'APPROVED';

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    if (!supplier) return;
    if (!bloodGroup) {
      setError('Choose a blood group.');
      return;
    }
    const count = Number(units);
    if (!Number.isInteger(count) || count < 1) {
      setError('Enter 1 or more units.');
      return;
    }
    if (count > available) {
      setError(`Only ${available} unit(s) of ${bloodGroup} are available.`);
      return;
    }
    setBusy(true);
    try {
      const response = await api.post<{ message: string }>('/api/hospital/blood-stock/requests', {
        supplier_hospital_id: supplier.id,
        blood_group: bloodGroup,
        units: count,
      });
      navigate('/hospital', { replace: true, state: { notice: response.data.message } });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (!loaded) {
    return (
      <Layout>
        <PageHeader
          eyebrow="Hospital"
          title="Request blood"
          subtitle="Loading the hospital and its blood availability…"
        />
        <div className="mx-auto mt-7 max-w-3xl space-y-5">
          <Skeleton lines={4} />
          <Skeleton lines={5} />
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <PageHeader
        eyebrow="Hospital"
        title={supplier?.name ? `Request blood from ${supplier.name}` : 'Request blood'}
        subtitle="The hospital is fixed for this request. It must approve or reject your request."
        actions={
          <Link to="/hospital" className="btn-outline px-3 text-sm">
            Back to hospital page
          </Link>
        }
      />

      <div className="mx-auto mt-6 max-w-3xl space-y-5">
        {error ? <Alert tone="error">{error}</Alert> : null}

        {!supplier ? (
          <div className="card">
            <div className="card-body">
              <EmptyState
                icon="building"
                title="Hospital not found"
                hint="This hospital is not in the approved list. Go back and pick another hospital."
              />
            </div>
          </div>
        ) : (
          <>
            <section className="card">
              <div className="card-head">
                <div>
                  <h2 className="text-base font-semibold text-ink-900">Hospital and blood availability</h2>
                  <p className="mt-0.5 text-sm text-ink-500">
                    Recorded units in this hospital's blood bank. You cannot change the hospital
                    on this page.
                  </p>
                </div>
              </div>
              <div className="card-body space-y-3 text-sm">
                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="eyebrow">Hospital</p>
                  <p className="mt-1 font-semibold text-ink-900">{supplier.name}</p>
                  {supplier.address ? (
                    <p className="mt-1 text-xs text-ink-600">{supplier.address}</p>
                  ) : null}
                  {supplier.blood_bank_floor ||
                  supplier.blood_bank_room ||
                  supplier.blood_bank_bed ? (
                    <p className="mt-1 text-xs text-ink-600">
                      {[
                        supplier.blood_bank_floor,
                        supplier.blood_bank_room,
                        supplier.blood_bank_bed,
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    </p>
                  ) : null}
                  {supplier.phone ? (
                    <p className="mt-1 text-xs text-ink-600">Phone: {supplier.phone}</p>
                  ) : null}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {STOCK_GROUPS.map((group) => (
                    <span
                      key={group}
                      className={`rounded-lg px-2.5 py-1 text-xs font-medium ${
                        (supplier.stock[group] ?? 0) > 0
                          ? 'bg-emerald-50 text-emerald-800'
                          : 'bg-slate-100 text-ink-500'
                      }`}
                    >
                      {group} {supplier.stock[group] ?? 0} unit
                      {(supplier.stock[group] ?? 0) === 1 ? '' : 's'}
                    </span>
                  ))}
                </div>
              </div>
            </section>

            {!canRequest ? (
              <Alert tone="warn">
                Only an approved hospital can request blood. Your hospital account is not
                approved yet.
              </Alert>
            ) : (
              <section className="card">
                <div className="card-head">
                  <div>
                    <h2 className="text-base font-semibold text-ink-900">Blood request</h2>
                    <p className="mt-0.5 text-sm text-ink-500">
                      The request stays pending until the hospital approves or rejects it.
                    </p>
                  </div>
                </div>
                <form className="card-body space-y-4" onSubmit={submit}>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <label className="label" htmlFor="request_group">
                        Blood group
                      </label>
                      <select
                        id="request_group"
                        className="input"
                        value={bloodGroup}
                        onChange={(e) => setBloodGroup(e.target.value)}
                        required
                      >
                        <option value="">Choose a blood group</option>
                        {STOCK_GROUPS.map((group) => (
                          <option key={group} value={group} disabled={(supplier.stock[group] ?? 0) < 1}>
                            {group} — {supplier.stock[group] ?? 0} unit
                            {(supplier.stock[group] ?? 0) === 1 ? '' : 's'} available
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="label" htmlFor="request_units">
                        Units needed
                      </label>
                      <input
                        id="request_units"
                        type="number"
                        min={1}
                        max={Math.max(available, 1)}
                        className="input"
                        value={units}
                        onChange={(e) => setUnits(e.target.value)}
                        required
                      />
                    </div>
                  </div>
                  {bloodGroup ? (
                    <p className="hint">
                      {available > 0
                        ? `${available} unit(s) of ${bloodGroup} are recorded at ${supplier.name}.`
                        : `${supplier.name} has no ${bloodGroup} units recorded.`}
                    </p>
                  ) : null}
                  <div className="alert-info">
                    <p>
                      A request is not approved automatically. When the supplying hospital
                      approves, the units move between the two recorded stock figures. If it
                      rejects, no stock changes.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="submit" className="btn-primary" disabled={busy}>
                      {busy ? 'Sending…' : 'Send blood request'}
                    </button>
                    <Link to="/hospital" className="btn-outline">
                      Cancel
                    </Link>
                  </div>
                </form>
              </section>
            )}
          </>
        )}
      </div>
    </Layout>
  );
}
