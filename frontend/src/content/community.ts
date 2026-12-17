export type CommunityPoint = {
  title: string;
  body: string;
};

export const COMMUNITY_GUIDELINES: CommunityPoint[] = [
  {
    title: 'Respect people',
    body: 'Treat donors, hospital staff and patients with respect. Do not pressure anyone to donate or respond to a request.',
  },
  {
    title: 'Consent comes first',
    body: 'A donor decides whether to respond. Do not share a donor’s details without permission, and do not contact donors outside the hospital handoff.',
  },
  {
    title: 'Protect privacy',
    body: 'Do not post patient references, requisition files, donor phone numbers, email addresses, exact locations or medical details in public places.',
  },
  {
    title: 'Avoid misleading medical claims',
    body: 'Do not claim that a blood group is compatible with a patient, that a donor is eligible, or that a donation is guaranteed. Those decisions belong to licensed blood-bank professionals.',
  },
];

export const PARTICIPATION_WAYS: CommunityPoint[] = [
  {
    title: 'Keep your profile current',
    body: 'Update your area, availability and contact details so hospitals do not waste time on an outdated profile.',
  },
  {
    title: 'Review notification preferences',
    body: 'Choose whether you want alerts and browser notifications. You can pause or withdraw consent whenever you want.',
  },
  {
    title: 'Respond voluntarily',
    body: 'Accept or decline a request based on your own choice. Skipping a request has no penalty.',
  },
  {
    title: 'Share verified awareness material',
    body: 'Use the Awareness and Components pages to share general information. Do not add medical claims or eligibility advice.',
  },
];

export const HOSPITAL_VERIFICATION_POINTS: string[] = [
  'Hospitals submit their official details and licence document for administrator review.',
  'Only approved hospitals appear in the verified hospital directory and on the map.',
  'Administrator approval is a platform verification step. It is not a clinical endorsement or a guarantee of care.',
  'A hospital can be suspended. Suspended hospitals cannot create new requests or manage visits.',
];

export const REPORTING_GUIDANCE: string[] = [
  'There is no public chat, social feed or public reporting form in this version.',
  'For a concern about a specific request, contact the hospital using its listed public phone number. Do not share patient or donor details.',
  'For a platform concern, contact the BloodConnect administrator for your deployment. Do not send passwords, donor contact details or medical records.',
  'If you see misleading medical claims or a privacy problem, stop sharing the content and report it to the platform administrator.',
];
