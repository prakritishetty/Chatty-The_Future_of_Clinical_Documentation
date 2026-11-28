export type Role = 'doctor' | 'receptionist' | 'patient';

export interface Me {
  id: string;
  role: Role;
  name: string;
  username: string;
  patient_id: string | null;
}

export interface Alert {
  label: string;
  severity: 'high' | 'medium' | 'low';
}

export interface Patient {
  id: string;
  name: string;
  phone: string | null;
  age: number | null;
  sex: string | null;
  language: string;
  address: string | null;
  file_no: string | null;
  alerts: Alert[];
  medical_history: { flags?: Record<string, boolean>; allergies?: string; medicines?: string; other?: string; updated_at?: string };
  notes: string | null;
  created_at: string | null;
  last_visit?: string | null;
  balance?: number;
  has_app?: boolean;
  invited?: boolean;
  open_tasks?: number;
}

export interface Med {
  drug: string;
  dose: string;
  frequency: string;
  days: number | null;
  notes: string;
}

export interface Note {
  chief_complaint: string;
  findings: string;
  diagnosis: string;
  treatment_done: string;
  plan: string;
  planned?: string[];
}

export interface Visit {
  id: string;
  patient_id: string;
  visit_date: string;
  source: string;
  teeth: number[];
  procedures: string[];
  medications: Med[];
  summary: Record<string, string>;
  created_at: string | null;
  transcript?: string | null;
  note?: Note;
  document_id?: string | null;
  audio_document_id?: string | null;
  prescription?: { items: Med[]; advice: string | null } | null;
}

export interface Doc {
  id: string;
  patient_id: string | null;
  kind: string;
  subtype: string | null;
  title: string;
  teeth: number[];
  taken_on: string | null;
  mime: string;
  size_bytes: number;
  visible_to_patient: boolean;
  uploaded_via: string;
  notes: string | null;
  created_at: string | null;
  url: string;
  thumb_url: string | null;
  patient_name?: string;
}

export interface BillingItem {
  label: string;
  amount: number;
  status: 'collected' | 'quoted';
}

export interface LabWork {
  work: string;
  teeth: number[];
  shade: string;
  lab_name: string;
}

export interface NextAppointment {
  date: string;
  time: string | null;
  reason: string;
}

export interface Source {
  visit_id: string;
  patient_id: string;
  patient_name: string;
  date: string;
  text: string;
}

export interface DraftData {
  intent: string;
  patient_name: string | null;
  note: Note;
  teeth: number[];
  procedures: string[];
  planned_procedures: string[];
  medications: Med[];
  alerts: Alert[];
  next_appointment: NextAppointment | null;
  billing: BillingItem[];
  lab_work: LabWork[];
  engine?: string;
  sources?: Source[];
}

export interface Candidate {
  id: string;
  name: string;
  phone: string | null;
  score: number;
}

export interface Draft {
  id: string;
  status: 'ready' | 'failed';
  transcript: string;
  intent: 'note' | 'question' | 'appointment';
  patient_id: string | null;
  heard_name: string | null;
  candidates: Candidate[];
  data: DraftData;
  answer: string | null;
  language: string | null;
  audio_url: string | null;
  error: string | null;
  created_at: string | null;
  ai: boolean;
}

export interface Appointment {
  id: string;
  patient_id: string;
  patient_name: string | null;
  patient_phone: string | null;
  alerts: Alert[];
  starts_at: string;
  duration_min: number;
  reason: string;
  status: string;
  notes: string | null;
  balance?: number;
  last_visit?: { date: string; text: string } | null;
}

export interface Task {
  id: string;
  patient_id: string;
  patient_name: string | null;
  title: string;
  details: string | null;
  kind: string;
  status: string;
  due_on: string | null;
  document_id: string | null;
  created_at: string | null;
  done_at: string | null;
}

export interface Payment {
  id: string;
  amount: number;
  method: string;
  reference: string | null;
  status: string;
  received_at: string | null;
}

export interface Bill {
  id: string;
  patient_id: string;
  patient_name: string | null;
  items: { label: string; amount: number }[];
  total: number;
  paid: number;
  claimed: number;
  due: number;
  status: string;
  notes: string | null;
  created_at: string | null;
  payments: Payment[];
}

export interface LabCase {
  id: string;
  patient_id: string;
  patient_name: string | null;
  lab_name: string;
  work: string;
  teeth: number[];
  shade: string | null;
  sent_on: string | null;
  due_on: string | null;
  status: string;
  notes: string | null;
  overdue: boolean;
}

export interface ImportEntry {
  date: string;
  date_written?: string;
  text: string;
  teeth: number[];
  procedures?: string[];
  amount: number | null;
}

export interface ImportJob {
  id: string;
  status: string;
  result: {
    patient?: { name?: string; age?: number | null; sex?: string; phone?: string; file_no?: string };
    entries?: ImportEntry[];
    raw_text?: string;
    legibility?: string;
    manual?: boolean;
  };
  candidates: Candidate[];
  patient_id: string | null;
  error: string | null;
  created_at: string | null;
  document: Doc | null;
}

export interface ScanJob {
  id: string;
  kind: string;
  patient_id: string | null;
  arch: string | null;
  board: Record<string, unknown>;
  status: string;
  progress: number;
  metrics: {
    conditions?: Record<string, unknown>;
    metrics?: Record<string, number | null>;
    stats?: Record<string, unknown> & { predicted?: Record<string, unknown> };
    seconds?: number;
  };
  error: string | null;
  model_url: string | null;
  created_at: string | null;
}

export interface Huddle {
  date: string;
  appointments: Appointment[];
  lab_due: LabCase[];
  patient_uploads: Doc[];
  stats: {
    appointments: number;
    done: number;
    collected_today: number;
    payments_to_verify: number;
    drafts: number;
    imports_to_review: number;
    appointment_requests: number;
  };
}

export interface Settings {
  clinic_name: string;
  doctor_name: string;
  clinic_phone: string;
  clinic_address: string;
  upi_vpa: string;
  upi_name: string;
}

export interface Upi {
  configured: boolean;
  due: number;
  uri?: string;
  svg?: string;
  payee?: string;
}

export interface ToothInfo {
  tooth: number;
  status: 'treated' | 'planned' | 'extracted' | 'noted';
  events: {
    date: string;
    kind: string;
    id: string;
    procedures?: string[];
    planned?: string[];
    text?: string;
    doc_kind?: string;
    subtype?: string | null;
    title?: string;
    thumb_url?: string | null;
  }[];
}
