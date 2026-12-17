import type { Role } from '../context/AuthContext';

/** The home page for each role. Used by routing and by redirects after login. */
export const HOME_BY_ROLE: Record<Role, string> = {
  DONOR: '/donor',
  HOSPITAL: '/hospital',
  ADMIN: '/admin',
};

const ROLE_LABEL: Record<Role, string> = {
  DONOR: 'Donor',
  HOSPITAL: 'Hospital',
  ADMIN: 'Administrator',
};

/** A human-readable role name, for example "Donor". */
export function roleLabel(role: Role): string {
  return ROLE_LABEL[role] ?? role;
}
