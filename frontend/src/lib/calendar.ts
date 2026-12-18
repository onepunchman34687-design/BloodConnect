import type { Camp, DonationVisit } from './types';

function escapeIcs(value: string): string {
  return value
    .replace(/\\/g, '\\\\')
    .replace(/;/g, '\\;')
    .replace(/,/g, '\\,')
    .replace(/\r?\n/g, '\\n');
}

function icsDate(date: Date): string {
  return date.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z');
}

function buildCalendar(options: {
  uid: string;
  start: string;
  end: string;
  summary: string;
  location: string;
  description: string;
}): string {
  const start = new Date(options.start);
  const end = new Date(options.end);
  const now = new Date();
  return [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//BloodConnect//Appointments//EN',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    'BEGIN:VEVENT',
    `UID:${escapeIcs(options.uid)}`,
    `DTSTAMP:${icsDate(now)}`,
    `DTSTART:${icsDate(start)}`,
    `DTEND:${icsDate(end)}`,
    `SUMMARY:${escapeIcs(options.summary)}`,
    `LOCATION:${escapeIcs(options.location)}`,
    `DESCRIPTION:${escapeIcs(options.description)}`,
    'END:VEVENT',
    'END:VCALENDAR',
    '',
  ].join('\r\n');
}

function downloadCalendar(filename: string, content: string): void {
  const blob = new Blob([content], { type: 'text/calendar;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function downloadVisitCalendar(visit: DonationVisit): void {
  if (!visit.scheduled_at) return;
  const hospital = visit.hospital;
  const place = [
    hospital.name,
    visit.place,
    hospital.blood_bank_floor,
    hospital.blood_bank_room,
    hospital.blood_bank_bed,
    hospital.address,
  ]
    .filter(Boolean)
    .join(', ');
  const start = new Date(visit.scheduled_at);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  const summary = `Blood donation appointment - ${hospital.name ?? 'Hospital'}`;
  const description = [
    'Appointment booked through BloodConnect.',
    visit.queue_token ? `Queue token: ${visit.queue_token}` : '',
    hospital.phone ? `Hospital phone: ${hospital.phone}` : '',
    hospital.arrival_instructions ?? '',
  ]
    .filter(Boolean)
    .join('\n');
  downloadCalendar(
    `bloodconnect-visit-${visit.id}.ics`,
    buildCalendar({
      uid: `visit-${visit.id}@bloodconnect.local`,
      start: start.toISOString(),
      end: end.toISOString(),
      summary,
      location: place,
      description,
    }),
  );
}

export function downloadCampCalendar(camp: Camp): void {
  if (!camp.starts_at) return;
  const start = new Date(camp.starts_at);
  const end = camp.ends_at
    ? new Date(camp.ends_at)
    : new Date(start.getTime() + 2 * 60 * 60 * 1000);
  const place = [camp.venue, camp.address, camp.hospital?.name].filter(Boolean).join(', ');
  const description = [
    camp.description ?? '',
    camp.hospital?.phone ? `Hospital phone: ${camp.hospital.phone}` : '',
    'Published on BloodConnect.',
  ]
    .filter(Boolean)
    .join('\n');
  downloadCalendar(
    `bloodconnect-camp-${camp.id}.ics`,
    buildCalendar({
      uid: `camp-${camp.id}@bloodconnect.local`,
      start: start.toISOString(),
      end: end.toISOString(),
      summary: `Blood donation camp - ${camp.title}`,
      location: place,
      description,
    }),
  );
}
