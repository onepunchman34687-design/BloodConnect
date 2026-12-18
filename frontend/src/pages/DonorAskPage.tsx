import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { Skeleton } from '../components/Skeleton';
import { formatDateTime } from '../lib/format';
import {
  BLOOD_GROUPS,
  type Consent,
  type DonorHospital,
  type DonorProfile,
} from '../lib/types';

type DetailForm = {
  full_name: string;
  phone: string;
  blood_group: string;
  date_of_birth: string;
  location_label: string;
  latitude: string;
  longitude: string;
};

function formFrom(profile: DonorProfile | null): DetailForm {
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

function pad2(value: number) {
  return String(value).padStart(2, '0');
}

function dateInputValue(date: Date) {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
}

function localDateTimeIso(date: string, time: string) {
  const [year, month, day] = date.split('-').map(Number);
  const [hour, minute] = time.split(':').map(Number);
  const chosen = new Date(year, month - 1, day, hour, minute);
  const offset = -chosen.getTimezoneOffset();
  const sign = offset >= 0 ? '+' : '-';
  const absolute = Math.abs(offset);
  return `${date}T${time}:00${sign}${pad2(Math.floor(absolute / 60))}:${pad2(absolute % 60)}`;
}

function fixedSlot(hospital: DonorHospital | null) {
  if (!hospital) return null;
  const date = new Date();
  date.setDate(date.getDate() + 1);
  const dateText = dateInputValue(date);
  const timeText = hospital.donation_open_time || '10:00';
  const iso = localDateTimeIso(dateText, timeText);
  return { dateText, timeText, iso, display: formatDateTime(iso) };
}

export function DonorAskPage() {
  const { hospitalId } = useParams();
  const navigate = useNavigate();
  const [consent, setConsent] = useState<Consent | null>(null);
  const [hospital, setHospital] = useState<DonorHospital | null>(null);
  const [form, setForm] = useState<DetailForm>(formFrom(null));
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  const consentGranted = consent?.status === 'GRANTED';
  const slot = useMemo(() => fixedSlot(hospital), [hospital]);

  const load = useCallback(async () => {
    try {
      const [profileResponse, hospitalsResponse] = await Promise.all([
        api.get<{ profile: DonorProfile; consent: Consent }>('/api/donor/profile'),
        api.get<{ hospitals: DonorHospital[] }>('/api/donor/hospitals'),
      ]);
      setConsent(profileResponse.data.consent);
      setForm(formFrom(profileResponse.data.profile));
      const match =
        hospitalsResponse.data.hospitals.find((row) => row.id === hospitalId) ?? null;
      setHospital(match);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoaded(true);
    }
  }, [hospitalId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    if (!hospital || !slot) return;
    if (
      !form.full_name.trim() ||
      !form.phone.trim() ||
      !form.blood_group ||
      !form.date_of_birth ||
      !form.location_label.trim() ||
      form.latitude === '' ||
      form.longitude === ''
    ) {
      setError('Fill in all your details.');
      return;
    }
    if (!consentGranted && !acceptedTerms) {
      setError('Tick the consent box to continue.');
      return;
    }

    setBusy(true);
    try {
      await api.put('/api/donor/profile', {
        full_name: form.full_name,
        phone: form.phone,
        blood_group: form.blood_group,
        date_of_birth: form.date_of_birth,
        latitude: Number(form.latitude),
        longitude: Number(form.longitude),
        location_label: form.location_label,
      });
      if (!consentGranted) {
        await api.post('/api/donor/consent', {
          accepted: true,
          version: consent?.current_version ?? '1.0',
        });
      }
      const response = await api.post<{ message: string }>(
        `/api/donor/hospitals/${hospital.id}/visits`,
        { scheduled_at: slot.iso },
      );
      navigate('/donor', { replace: true, state: { notice: response.data.message } });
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
          eyebrow="Donor"
          title="Ask to donate"
          subtitle="Loading the hospital and your details…"
        />
        <div className="mx-auto mt-7 max-w-3xl space-y-5">
          <Skeleton lines={4} />
          <Skeleton lines={6} />
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <PageHeader
        eyebrow="Donor"
        title={hospital?.name ? `Ask to donate at ${hospital.name}` : 'Ask to donate'}
        subtitle="Check the hospital and the fixed time, then enter your details."
        actions={
          <Link to="/donor" className="btn-outline px-3 text-sm">
            Back to donor page
          </Link>
        }
      />

      <div className="mx-auto mt-6 max-w-3xl space-y-5">
        {error ? <Alert tone="error">{error}</Alert> : null}

        {!hospital ? (
          <div className="card">
            <div className="card-body">
              <EmptyState
                icon="building"
                title="Hospital not found"
                hint="This hospital is not in the verified list. Go back and pick another hospital."
              />
            </div>
          </div>
        ) : (
          <>
            <section className="card">
              <div className="card-head">
                <div>
                  <h2 className="text-base font-semibold text-ink-900">Donation appointment</h2>
                  <p className="mt-0.5 text-sm text-ink-500">
                    The hospital and the time are fixed for this booking. You cannot change them
                    on this page.
                  </p>
                </div>
              </div>
              <div className="card-body space-y-3 text-sm">
                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="eyebrow">Hospital</p>
                  <p className="mt-1 font-semibold text-ink-900">{hospital.name}</p>
                  {hospital.address ? (
                    <p className="mt-1 text-xs text-ink-600">{hospital.address}</p>
                  ) : null}
                  {hospital.blood_bank_floor ||
                  hospital.blood_bank_room ||
                  hospital.blood_bank_bed ? (
                    <p className="mt-1 text-xs text-ink-600">
                      {[
                        hospital.blood_bank_floor,
                        hospital.blood_bank_room,
                        hospital.blood_bank_bed,
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    </p>
                  ) : null}
                  <p className="mt-1 text-xs text-ink-600">
                    {hospital.donation_open_time && hospital.donation_close_time
                      ? `Donation time: ${hospital.donation_days || 'Open'} ${hospital.donation_open_time}–${hospital.donation_close_time}`
                      : hospital.donation_days
                        ? `Donation days: ${hospital.donation_days}. Call the hospital for the time.`
                        : 'Call the hospital for the donation time.'}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-200 p-4">
                  <p className="eyebrow">Appointment timing (fixed)</p>
                  <p className="mt-1 font-semibold text-ink-900">{slot?.display}</p>
                  <p className="mt-1 text-xs text-ink-500">
                    The hospital can still contact you to change the time or place if needed.
                  </p>
                </div>
              </div>
            </section>

            {hospital.open_visit ? (
              <Alert tone="warn">
                You already have an open donation visit at this hospital. Cancel it from your
                donor page before you book again.
              </Alert>
            ) : (
              <section className="card">
                <div className="card-head">
                  <div>
                    <h2 className="text-base font-semibold text-ink-900">Your details</h2>
                    <p className="mt-0.5 text-sm text-ink-500">
                      The hospital sees these details for your visit. Your location is stored
                      rounded to about 1 km.
                    </p>
                  </div>
                </div>
                <form className="card-body space-y-4" onSubmit={submit}>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <label className="label" htmlFor="ask_full_name">
                        Full name
                      </label>
                      <input
                        id="ask_full_name"
                        className="input"
                        value={form.full_name}
                        onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                        autoComplete="name"
                        required
                      />
                    </div>
                    <div>
                      <label className="label" htmlFor="ask_phone">
                        Mobile number
                      </label>
                      <input
                        id="ask_phone"
                        className="input"
                        inputMode="tel"
                        value={form.phone}
                        onChange={(e) => setForm({ ...form, phone: e.target.value })}
                        autoComplete="tel"
                        required
                      />
                    </div>
                    <div>
                      <label className="label" htmlFor="ask_blood_group">
                        Blood group
                      </label>
                      <select
                        id="ask_blood_group"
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
                      <label className="label" htmlFor="ask_date_of_birth">
                        Date of birth
                      </label>
                      <input
                        id="ask_date_of_birth"
                        type="date"
                        className="input"
                        value={form.date_of_birth}
                        onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })}
                        required
                      />
                    </div>
                    <div>
                      <label className="label" htmlFor="ask_latitude">
                        Latitude
                      </label>
                      <input
                        id="ask_latitude"
                        className="input"
                        inputMode="decimal"
                        value={form.latitude}
                        onChange={(e) => setForm({ ...form, latitude: e.target.value })}
                        required
                      />
                    </div>
                    <div>
                      <label className="label" htmlFor="ask_longitude">
                        Longitude
                      </label>
                      <input
                        id="ask_longitude"
                        className="input"
                        inputMode="decimal"
                        value={form.longitude}
                        onChange={(e) => setForm({ ...form, longitude: e.target.value })}
                        required
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="label" htmlFor="ask_location_label">
                        Area and city
                      </label>
                      <input
                        id="ask_location_label"
                        className="input"
                        placeholder="For example: Indiranagar, Bengaluru"
                        value={form.location_label}
                        onChange={(e) => setForm({ ...form, location_label: e.target.value })}
                        required
                      />
                    </div>
                  </div>

                  {consentGranted ? (
                    <p className="text-sm text-emerald-700">
                      Consent is already recorded. You can withdraw it later on your donor page.
                    </p>
                  ) : (
                    <div className="space-y-3 rounded-xl border border-slate-200 p-4">
                      <p className="text-sm font-medium text-ink-900">Consent</p>
                      <ul className="space-y-1.5 text-xs leading-relaxed text-ink-600">
                        {(consent?.terms ?? []).map((term) => (
                          <li key={term}>{term}</li>
                        ))}
                      </ul>
                      <label className="flex items-start gap-2 text-sm text-ink-700">
                        <input
                          type="checkbox"
                          className="mt-1"
                          checked={acceptedTerms}
                          onChange={(e) => setAcceptedTerms(e.target.checked)}
                        />
                        I accept these terms.
                      </label>
                    </div>
                  )}

                  <div className="alert-info">
                    <p>
                      BloodConnect does not decide who can donate. Hospital staff screen every
                      donor at the blood bank before donation.
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button type="submit" className="btn-primary" disabled={busy}>
                      {busy ? 'Booking…' : 'Confirm donation appointment'}
                    </button>
                    <Link to="/donor" className="btn-outline">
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
