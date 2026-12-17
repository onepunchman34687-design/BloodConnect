import { StatusBadge } from './StatusBadge';

export type HospitalCardData = {
  name: string | null;
  address: string | null;
  phone: string | null;
  blood_bank_floor?: string | null;
  blood_bank_room?: string | null;
  blood_bank_bed?: string | null;
  donation_days?: string | null;
  donation_open_time?: string | null;
  donation_close_time?: string | null;
};

export function HospitalCard({
  hospital,
  distanceKm,
}: {
  hospital: HospitalCardData;
  distanceKm?: number | null;
}) {
  const location = [
    hospital.blood_bank_floor,
    hospital.blood_bank_room,
    hospital.blood_bank_bed,
  ]
    .filter(Boolean)
    .join(' · ');
  const timing =
    hospital.donation_open_time && hospital.donation_close_time
      ? `${hospital.donation_days || 'Open'} ${hospital.donation_open_time}–${hospital.donation_close_time}`
      : hospital.donation_days
        ? `${hospital.donation_days} · call for times`
        : 'Call the hospital for donation times.';

  return (
    <article className="rounded-xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-ink-900">{hospital.name ?? 'Hospital'}</h3>
          {hospital.address ? (
            <p className="mt-1 text-xs text-ink-500">{hospital.address}</p>
          ) : null}
        </div>
        <StatusBadge tone="green">Verified hospital</StatusBadge>
      </div>
      {location ? <p className="mt-2 text-xs text-ink-600">{location}</p> : null}
      <p className="mt-1 text-xs text-ink-600">{timing}</p>
      {hospital.phone ? <p className="mt-1 text-xs text-ink-500">Phone: {hospital.phone}</p> : null}
      {distanceKm != null ? (
        <p className="mt-1 text-xs text-ink-500">
          About {distanceKm.toFixed(1)} km from your approximate location. This is not medical
          compatibility.
        </p>
      ) : null}
    </article>
  );
}
