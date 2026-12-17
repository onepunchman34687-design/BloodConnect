import type { Availability, RequestStatus, ResponseState, VisitStatus } from './types';

const STATUS_LABEL: Record<RequestStatus, string> = {
  OPEN: 'Open',
  ALERTING: 'Alerting donors',
  PARTIALLY_ACCEPTED: 'Partly accepted',
  ACCEPTED: 'Target reached',
  NO_DONOR_FOUND: 'No donor found',
  FULFILLED: 'Fulfilled',
  CANCELLED: 'Cancelled',
  EXPIRED: 'Expired',
};

const RESPONSE_LABEL: Record<ResponseState, string> = {
  ALERTED: 'Alerted',
  ACCEPTED: 'Accepted',
  CONTACTED: 'Contacted',
  ARRIVAL_CONFIRMED: 'Arrival confirmed',
  DONATION_COMPLETED: 'Donation completed',
  DID_NOT_ARRIVE: 'Did not arrive',
  DONATION_NOT_COMPLETED: 'Donation not completed',
  DECLINED: 'Declined',
  WITHDRAWN: 'Withdrawn',
};

export function statusLabel(status: string): string {
  return STATUS_LABEL[status as RequestStatus] ?? status;
}

export function responseLabel(state: ResponseState): string {
  return RESPONSE_LABEL[state] ?? state;
}

export type Tone = 'amber' | 'green' | 'slate' | 'brand';

export function statusTone(value: string): Tone {
  const status = value as RequestStatus;
  switch (status) {
    case 'ACCEPTED':
    case 'FULFILLED':
      return 'green';
    case 'ALERTING':
    case 'PARTIALLY_ACCEPTED':
      return 'brand';
    case 'OPEN':
      return 'amber';
    default:
      return 'slate';
  }
}

export function responseTone(state: ResponseState): Tone {
  switch (state) {
    case 'ACCEPTED':
    case 'CONTACTED':
    case 'ARRIVAL_CONFIRMED':
    case 'DONATION_COMPLETED':
      return 'green';
    case 'ALERTED':
      return 'brand';
    case 'DECLINED':
    case 'WITHDRAWN':
    case 'DID_NOT_ARRIVE':
    case 'DONATION_NOT_COMPLETED':
      return 'slate';
    default:
      return 'slate';
  }
}

/** "1 Jun 2026, 14:30" in the viewer's local time zone. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/** "14 Dec, 09:23" — for small summary cards. */
export function formatShortDateTime(value: string | null | undefined): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString(undefined, {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}

/** Value for an <input type="datetime-local"> in local time. */
export function toLocalInput(value: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}T${pad(
    value.getHours(),
  )}:${pad(value.getMinutes())}`;
}

export function availabilityLabel(availability: Availability): string {
  if (availability.status === 'UNKNOWN') return 'Donors not checked';
  if (availability.status === 'NONE') return 'No donor to alert';
  const count = availability.donors_available ?? 0;
  return `${count} donor${count === 1 ? '' : 's'} ready to alert`;
}

export function availabilityTone(status: Availability['status']): Tone {
  if (status === 'AVAILABLE') return 'green';
  if (status === 'FEW') return 'amber';
  return 'slate';
}

const VISIT_LABEL: Record<VisitStatus, string> = {
  REQUESTED: 'Waiting for a time',
  SCHEDULED: 'Scheduled',
  COMPLETED: 'Completed',
  CANCELLED: 'Cancelled',
};

export function visitLabel(status: VisitStatus): string {
  return VISIT_LABEL[status] ?? status;
}

export function visitTone(status: VisitStatus): Tone {
  if (status === 'COMPLETED') return 'green';
  if (status === 'SCHEDULED') return 'brand';
  if (status === 'REQUESTED') return 'amber';
  return 'slate';
}

/** Add the browser offset to a datetime-local value, e.g. "...T11:20+05:30". */
export function toOffsetIso(value: string): string {
  const offset = -new Date(value).getTimezoneOffset();
  const sign = offset >= 0 ? '+' : '-';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${value}:00${sign}${pad(Math.floor(Math.abs(offset) / 60))}:${pad(
    Math.abs(offset) % 60,
  )}`;
}

export function humanComponent(component: string): string {
  return component
    .split('_')
    .map((part) => part.charAt(0) + part.slice(1).toLowerCase())
    .join(' ');
}
