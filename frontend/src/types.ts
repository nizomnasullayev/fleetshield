export type Role = "owner" | "admin" | "editor" | "viewer";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
}

export interface Company {
  id: number;
  name: string;
  dot_number: string | null;
  mc_number: string | null;
}

export interface Me {
  user: User;
  company: Company;
}

export interface Driver {
  id: number;
  first_name: string;
  last_name: string;
  phone: string | null;
  email: string | null;
  address_street: string | null;
  address_city: string | null;
  address_state: string | null;
  address_zip: string | null;
  cdl_number: string | null;
  cdl_state: string | null;
  cdl_expiry: string | null;
  medical_card_expiry: string | null;
  hire_date: string | null;
  date_of_birth: string | null;
  truck_id: number | null;
  status: DriverStatus;
  termination_date: string | null;
  paperwork_status: ChecklistStatus | null;
  drug_test_status: ChecklistStatus | null;
  clearinghouse_status: ChecklistStatus | null;
  mvr_status: ChecklistStatus | null;
  clearinghouse_date: string | null;
  mvr_date: string | null;
}

export type DriverStatus = "active" | "inactive" | "terminated";
/** Hiring checklist item. null = not started. */
export type ChecklistStatus = "waiting" | "done" | "na";

export interface CdlScan {
  source: "barcode" | "ocr" | "ai";
  first_name: string | null;
  last_name: string | null;
  cdl_number: string | null;
  cdl_state: string | null;
  cdl_expiry: string | null;
  license_class: string | null;
  address_street: string | null;
  address_city: string | null;
  address_state: string | null;
  address_zip: string | null;
  warnings: string[];
}

export interface Truck {
  id: number;
  unit_number: string;
  vin: string | null;
  make: string | null;
  model: string | null;
  year: number | null;
  plate_number: string | null;
  plate_state: string | null;
  registration_expiry: string | null;
  annual_inspection_due: string | null;
  insurance_expiry: string | null;
  status: "active" | "inactive";
  permits: Permit[];
}

export type PermitKind = "ifta" | "ny_hut" | "kyu" | "nm" | "or" | "ct" | "carb" | "prepass";

/** A state permit or account the truck has. Not in the list = doesn't have it. */
export interface Permit {
  kind: PermitKind;
  number: string | null;
  expiry: string | null;
}

export interface RegistrationScan {
  source: "barcode" | "ocr" | "ai";
  unit_number: string | null;
  vin: string | null;
  vin_valid: boolean;
  year: number | null;
  make: string | null;
  model: string | null;
  plate_number: string | null;
  plate_state: string | null;
  registration_expiry: string | null;
  warnings: string[];
}

export interface DocumentItem {
  id: number;
  driver_id: number | null;
  truck_id: number | null;
  doc_type: string;
  title: string;
  expiry_date: string | null;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_at: string;
}

export interface Alert {
  kind: "driver" | "truck" | "document";
  entity_id: number;
  name: string;
  item: string;
  due_date: string;
  days_left: number;
  status: "expired" | "due_soon";
}

export interface Dashboard {
  drivers: number;
  trucks: number;
  documents: number;
  expired: number;
  due_soon: number;
  window_days: number;
  alerts: Alert[];
}

export interface Activity {
  id: number;
  user_name: string;
  action: string;
  entity_type: string;
  entity_id: number | null;
  detail: string;
  created_at: string;
}

export const DOC_TYPES: Record<string, string> = {
  cdl: "CDL",
  medical_card: "Medical card",
  mvr: "MVR",
  drug_test: "Drug test",
  application: "Application",
  registration: "Registration",
  insurance: "Insurance",
  inspection: "Inspection",
  permit: "Permit",
  lease: "Lease",
  other: "Other",
};

// ---------- FMCSA ----------

export interface FmcsaViolation {
  code: string;
  description: string;
  basic: string;
  oos: boolean;
  unit: string | null;
}

export interface FmcsaInspection {
  id: string;
  report_number: string | null;
  date: string | null;
  state: string | null;
  level: string;
  level_name: string;
  unit: string | null;
  vin: string | null;
  plate: string | null;
  driver_oos: boolean;
  vehicle_oos: boolean;
  hazmat_oos: boolean;
  violations: FmcsaViolation[];
}

export interface FmcsaAuthority {
  docket: string | null;
  type: string | null;
  status: string;
  bipd_on_file: number;
  bipd_required: number;
  cargo_on_file: boolean;
  bond_on_file: boolean;
}

export interface FmcsaReport {
  dot_number: string;
  fetched_at: string;
  is_mine: boolean;
  warning: string | null;
  truck_matches: Record<string, string>;
  carrier: {
    legal_name: string | null;
    dba_name: string | null;
    status: string;
    operation: string | null;
    classification: string | null;
    street: string | null;
    city: string | null;
    state: string | null;
    zip: string | null;
    phone: string | null;
    power_units: number;
    drivers: number;
    hazmat: boolean;
    dockets: string[];
    mcs150_date: string | null;
    mcs150_mileage: number | null;
    mcs150_mileage_year: string | null;
    mcs150_overdue: boolean;
    safety_rating: string | null;
    safety_rating_date: string | null;
    added: string | null;
  };
  authority: FmcsaAuthority[];
  inspections: {
    total: number;
    with_violations: number;
    driver_checked: number;
    driver_oos: number;
    driver_oos_rate: number | null;
    vehicle_checked: number;
    vehicle_oos: number;
    vehicle_oos_rate: number | null;
    first_date: string | null;
    last_date: string | null;
  };
  violations_total: number;
  basics: { name: string; violations: number; oos: number }[];
  top_violations: { code: string; description: string; basic: string; count: number; oos: number }[];
  recent: FmcsaInspection[];
  recent_limit: number;
}

// ---------- Reminders ----------

export interface ReminderSettings {
  enabled: boolean;
  email_enabled: boolean;
  emails: string[];
  days: number[];
}

export interface ReminderItem extends Alert {
  step: string;
  step_label: string;
  channels: Channel[];
}

export type Channel = "email" | "telegram";

export interface TelegramChat {
  id: number;
  title: string;
  kind: "private" | "group" | "supergroup" | "channel";
  created_at: string;
}

export interface TelegramStatus {
  configured: boolean;
  bot_username: string | null;
  chats: TelegramChat[];
}

export interface TelegramLink {
  url: string;
  group_url: string;
  expires_at: string;
}

export interface ReminderStatus {
  settings: ReminderSettings;
  default_emails: string[];
  email_configured: boolean;
  telegram: TelegramStatus;
  send_hour: number;
  pending: ReminderItem[];
}

export interface ReminderRun {
  id: number;
  channel: Channel | null; // null: older email runs
  trigger: "daily" | "manual" | "test";
  status: "sent" | "failed" | "nothing_due";
  items: number;
  recipients: string;
  detail: string;
  created_at: string;
}

// ---------- Team ----------

export interface Member extends User {
  last_login_at: string | null;
  created_at: string;
}

export interface Invite {
  id: number;
  email: string;
  role: Role;
  invited_by_name: string;
  expires_at: string;
  created_at: string;
}

export interface Team {
  members: Member[];
  invites: Invite[];
  email_configured: boolean;
}

export interface InviteCreated {
  invite: Invite;
  link: string;
  emailed: boolean;
  email_error: string | null;
}

export interface InviteInfo {
  company_name: string;
  email: string;
  role: Role;
  invited_by_name: string;
}

// ---------- Import from Excel / CSV ----------

export interface ImportPermit {
  have: boolean;
  number: string | null;
  expiry: string | null;
}

export interface ImportRow {
  driver: (Partial<Driver> & { first_name: string; last_name: string }) | null;
  truck: (Partial<Truck> & { unit_number: string }) | null;
  permits: Partial<Record<PermitKind, ImportPermit>>;
}

export interface PreviewRow extends ImportRow {
  sheet: string;
  row: number;
  issues: string[];
  ok: boolean;
  driver_action: "new" | "update" | null;
  truck_action: "new" | "update" | null;
}

export interface ImportSheet {
  name: string;
  used: boolean;
  status: DriverStatus | null;
  columns: { header: string; field: string; label: string }[];
  ignored: string[];
}

export interface ImportPreview {
  sheets: ImportSheet[];
  rows: PreviewRow[];
}

export interface ImportResult {
  drivers_added: number;
  drivers_updated: number;
  trucks_added: number;
  trucks_updated: number;
}
