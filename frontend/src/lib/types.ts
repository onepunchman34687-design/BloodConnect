export type BloodGroup = 'O+' | 'O-' | 'A+' | 'A-' | 'B+' | 'B-' | 'AB+' | 'AB-';

export const BLOOD_GROUPS: BloodGroup[] = ['O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-'];

export type RequestStatus =
  | 'OPEN'
  | 'ALERTING'
  | 'PARTIALLY_ACCEPTED'
  | 'ACCEPTED'
  | 'NO_DONOR_FOUND'
  | 'FULFILLED'
  | 'CANCELLED'
  | 'EXPIRED';

export type ResponseState =
  | 'ALERTED'
  | 'ACCEPTED'
  | 'CONTACTED'
  | 'ARRIVAL_CONFIRMED'
  | 'DONATION_COMPLETED'
  | 'DID_NOT_ARRIVE'
  | 'DONATION_NOT_COMPLETED'
  | 'DECLINED'
  | 'WITHDRAWN';

export type DonorProfile = {
  full_name: string | null;
  phone: string | null;
  email: string | null;
  blood_group: BloodGroup | null;
  date_of_birth: string | null;
  age: number | null;
  location_label: string | null;
  latitude: number | null;
  longitude: number | null;
  is_available: boolean;
  alerts_enabled: boolean;
  last_donation_date: string | null;
  donation_source: string;
  consent_status: 'GRANTED' | 'WITHDRAWN';
  consent_at: string | null;
  consent_version: string | null;
};

export type Consent = {
  status: 'GRANTED' | 'WITHDRAWN';
  consent_at: string | null;
  stored_version: string | null;
  current_version: string;
  terms: string[];
  missing_fields: string[];
};

export type HospitalSummary = {
  id: string | null;
  name: string | null;
  address: string | null;
  phone: string | null;
  arrival_instructions: string | null;
  blood_bank_floor: string | null;
  blood_bank_room: string | null;
  blood_bank_bed: string | null;
  donation_days: string | null;
  donation_open_time: string | null;
  donation_close_time: string | null;
};

export type BloodRequest = {
  id: string;
  patient_reference: string;
  blood_group: BloodGroup;
  component: string;
  units_required: number;
  acceptance_target: number;
  urgency: 'URGENT' | 'ROUTINE' | 'CRITICAL';
  required_by: string;
  status: RequestStatus;
  created_at: string | null;
  round_started_at: string | null;
  round_deadline_at: string | null;
  current_wave_number: number;
  current_radius_km: number;
  cancellation_reason: string | null;
  hospital?: HospitalSummary;
  progress?: Progress;
  availability?: Availability | null;
};

export type Availability = {
  status: 'AVAILABLE' | 'FEW' | 'NONE' | 'UNKNOWN';
  donors_available: number | null;
  radius_km: number;
};

export type VisitStatus = 'REQUESTED' | 'SCHEDULED' | 'COMPLETED' | 'CANCELLED';

export type DonationVisit = {
  id: string;
  status: VisitStatus;
  requested_at: string | null;
  scheduled_at: string | null;
  place: string | null;
  notes: string | null;
  queue_token: string | null;
  completed_at: string | null;
  hospital: {
    id: string;
    name: string | null;
    address: string | null;
    phone: string | null;
    arrival_instructions: string | null;
    blood_bank_floor: string | null;
    blood_bank_room: string | null;
    blood_bank_bed: string | null;
    donation_days: string | null;
    donation_open_time: string | null;
    donation_close_time: string | null;
  };
  donor?: {
    full_name: string | null;
    phone: string | null;
    blood_group: BloodGroup | null;
    last_donation_date: string | null;
  };
};

export type DonorHospital = {
  id: string;
  name: string | null;
  address: string | null;
  phone: string | null;
  arrival_instructions: string | null;
  blood_bank_floor: string | null;
  blood_bank_room: string | null;
  blood_bank_bed: string | null;
  donation_days: string | null;
  donation_open_time: string | null;
  donation_close_time: string | null;
  distance_km: number | null;
  is_nearby?: boolean;
  open_visit: DonationVisit | null;
};

export type Progress = {
  accepted: number;
  target: number;
  remaining: number;
  is_final: boolean;
  responses: Record<string, number>;
  wave_number: number;
  radius_km: number;
};

export type DonorRequest = BloodRequest & {
  response_state: ResponseState;
  notified_at: string | null;
  can_respond: boolean;
  can_withdraw: boolean;
};

export type DocumentRow = {
  id: string;
  doc_type: string;
  original_name: string | null;
  size_bytes: number;
  uploaded_at: string | null;
};

export type Hospital = {
  id: string;
  name: string | null;
  address: string | null;
  phone: string | null;
  contact_email: string | null;
  representative_name: string | null;
  latitude: number | null;
  longitude: number | null;
  arrival_instructions: string | null;
  blood_bank_floor: string | null;
  blood_bank_room: string | null;
  blood_bank_bed: string | null;
  donation_days: string | null;
  donation_open_time: string | null;
  donation_close_time: string | null;
  status: 'PENDING' | 'SUBMITTED' | 'UNDER_REVIEW' | 'APPROVED' | 'REJECTED' | 'SUSPENDED';
  submitted_at: string | null;
  rejection_reason: string | null;
  suspension_reason: string | null;
  is_complete: boolean;
  has_licence?: boolean;
  documents?: DocumentRow[];
  user_email?: string | null;
};

export type TimelineRow = {
  event_type: string;
  old_status: string | null;
  new_status: string | null;
  detail: Record<string, unknown> | null;
  created_at: string | null;
};

export type RoundRow = {
  id: string;
  round_number: number;
  started_at: string | null;
  deadline_at: string | null;
  status: 'RUNNING' | 'ENDED';
  end_reason: string | null;
};

export type RequestDetail = {
  request: BloodRequest & {
    availability?: Availability | null;
    progress: Progress;
    contact_visible: boolean;
    requisition_name: string | null;
    target_history: Array<Record<string, unknown>>;
  };
  donors: HospitalDonor[];
  rounds: RoundRow[];
  events: TimelineRow[];
  can_start_round: boolean;
};

export type HospitalDonor = {
  donor_id: string;
  state: ResponseState;
  responded_at: string | null;
  arrived_at: string | null;
  outcome_at: string | null;
  full_name?: string | null;
  phone?: string | null;
};

export type DonationRecord = {
  id: string;
  donated_on: string | null;
  component: string;
  hospital_id: string | null;
  hospital_name: string | null;
  verified: boolean;
  source: string | null;
  verified_at: string | null;
  notes: string | null;
  created_at: string | null;
};

export type Milestone = {
  code: string;
  label: string;
  achieved: boolean;
};

export type DonationRecordStats = {
  total: number;
  verified: number;
  self_reported: number;
  most_recent: string | null;
  milestones: Milestone[];
};

export type Article = {
  id: string;
  slug: string;
  title: string;
  category: string;
  summary: string | null;
  body?: string;
  is_published: boolean;
  created_at: string | null;
  updated_at: string | null;
};

export type Camp = {
  id: string;
  title: string;
  description: string | null;
  venue: string;
  address: string | null;
  latitude: number | null;
  longitude: number | null;
  starts_at: string | null;
  ends_at: string | null;
  contact_name: string | null;
  contact_phone: string | null;
  contact_email: string | null;
  capacity: number | null;
  registered_count: number;
  status: string;
  registered?: boolean;
  hospital: { id: string | null; name: string | null; address: string | null; phone: string | null };
};

export type Campaign = {
  id: string;
  title: string;
  body: string;
  category: string;
  starts_at: string | null;
  ends_at: string | null;
  status: string;
  created_at: string | null;
};

export type CommunityOverview = {
  verified_hospitals: number;
  active_requests: number;
  upcoming_camps: number;
  published_campaigns: number;
  note: string;
};

export type CommunityHospital = {
  id: string;
  name: string | null;
  address: string | null;
  phone: string | null;
  contact_email: string | null;
  latitude: number | null;
  longitude: number | null;
  blood_bank_floor: string | null;
  blood_bank_room: string | null;
  blood_bank_bed: string | null;
  donation_days: string | null;
  donation_open_time: string | null;
  donation_close_time: string | null;
};

export type ShareableRequest = {
  id: string;
  blood_group: string;
  component: string;
  urgency: string;
  status: string;
  required_by: string;
  hospital: {
    id: string | null;
    name: string | null;
    address: string | null;
    phone: string | null;
    blood_bank_floor: string | null;
    blood_bank_room: string | null;
    blood_bank_bed: string | null;
    donation_days: string | null;
    donation_open_time: string | null;
    donation_close_time: string | null;
  } | null;
  link: string;
};

export type MapHospital = {
  id: string;
  name: string | null;
  address: string | null;
  phone: string | null;
  latitude: number | null;
  longitude: number | null;
  blood_bank_floor: string | null;
  blood_bank_room: string | null;
  blood_bank_bed: string | null;
  donation_days: string | null;
  donation_open_time: string | null;
  donation_close_time: string | null;
};

export type MapRequest = {
  id: string;
  blood_group: string;
  component: string;
  urgency: string;
  status: string;
  required_by: string;
  units_required: number;
  hospital: {
    id: string;
    name: string | null;
    address: string | null;
    phone: string | null;
    latitude: number;
    longitude: number;
  };
  link: string;
};

export type StockRequestStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'CANCELLED';

export type QueueStatus = {
  token_number: string | null;
  status: string | null;
  queue_position: number | null;
};

export type StockRequestHospital = {
  id: string;
  name: string | null;
  address: string | null;
  phone: string | null;
  blood_bank_floor: string | null;
  blood_bank_room: string | null;
  blood_bank_bed: string | null;
};

export type BloodStockRequest = {
  id: string;
  status: StockRequestStatus;
  blood_group: string;
  units: number;
  created_at: string | null;
  responded_at: string | null;
  requester: StockRequestHospital | null;
  supplier: StockRequestHospital | null;
};

export type OtherHospitalStock = {
  id: string;
  name: string | null;
  address: string | null;
  phone: string | null;
  blood_bank_floor: string | null;
  blood_bank_room: string | null;
  blood_bank_bed: string | null;
  stock: Record<string, number>;
};

export type NotificationRow = {
  id: string;
  request_id: string | null;
  title: string;
  body: string;
  read_at: string | null;
  created_at: string | null;
};
