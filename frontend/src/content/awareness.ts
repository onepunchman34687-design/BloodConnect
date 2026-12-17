export type ContentStep = {
  title: string;
  body: string;
};

export const DONOR_STEPS: ContentStep[] = [
  {
    title: 'Create a donor account',
    body: 'Register with an email address and password. You choose whether to complete a donor profile and whether to grant consent.',
  },
  {
    title: 'Set your preferences',
    body: 'You choose your blood group, an approximate area, availability and alert settings. You can pause or withdraw consent at any time.',
  },
  {
    title: 'Receive a request alert',
    body: 'A verified hospital can create a request for donor mobilisation. When matching is enabled, nearby willing donors may receive an alert. Automatic matching is disabled by default in this project.',
  },
  {
    title: 'Respond voluntarily',
    body: 'You can accept, decline or ignore a request. If you accept, the hospital can see your name and phone number so it can contact you about the visit.',
  },
  {
    title: 'Visit the hospital',
    body: 'The hospital sets the time and place. The hospital blood bank screens every donor and decides whether a donation can go ahead.',
  },
];

export const HOSPITAL_STEPS: ContentStep[] = [
  {
    title: 'Register the hospital',
    body: 'A hospital account is created and the hospital enters its official details, donation timing and blood bank location.',
  },
  {
    title: 'Submit licence documents',
    body: 'The hospital uploads its licence document and submits the profile for review. Documents are stored privately.',
  },
  {
    title: 'Administrator review',
    body: 'An administrator reviews the submitted details and licence document, then approves, rejects or suspends the hospital. Approval is an administrative check, not a clinical endorsement.',
  },
  {
    title: 'Create a request',
    body: 'An approved hospital can create a blood request with a requisition slip. Patient references and requisition files stay private.',
  },
  {
    title: 'Contact accepting donors',
    body: 'The hospital sees donor contact details only after a donor accepts. The hospital records arrival and donation outcomes, and the blood bank makes all medical decisions.',
  },
];

export const VISIT_PREPARATION: string[] = [
  'Check the hospital donation days and times on the hospital card, and call the hospital if you are unsure.',
  'Follow the hospital blood bank’s instructions about food, drink, medicines and documents to bring.',
  'Tell the blood bank staff about any health conditions, medicines or recent illness before screening.',
  'Do not travel to donate if you feel unwell. Contact the hospital to cancel or change your visit.',
  'Ask the blood bank for specific advice. BloodConnect does not give individual medical advice.',
];

export const VISIT_EXPECTATIONS: string[] = [
  'Registration and identity checks at the blood bank.',
  'A screening and medical assessment by trained blood bank staff.',
  'The blood bank decides whether you can donate on that day.',
  'If cleared, the donation is carried out by licensed blood bank professionals.',
  'Rest and post-donation guidance are provided by the hospital.',
];

export const AWARENESS_BOUNDARIES: string[] = [
  'BloodConnect connects willing donors with verified hospitals requesting donor mobilisation.',
  'BloodConnect is not a blood inventory system and does not replace a licensed blood bank or medical professional.',
  'Eligibility, screening, compatibility testing and the decision to donate belong to licensed blood-bank professionals.',
  'BloodConnect never declares a donor medically eligible or compatible, and never confirms that a donation will happen.',
  'Responding is always voluntary. You can pause alerts, withdraw consent or stop participating at any time.',
];
