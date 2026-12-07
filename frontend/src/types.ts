export interface User {
  id: number;
  email: string;
  full_name: string;
  role: string;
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
  cdl_number: string | null;
  cdl_state: string | null;
  cdl_expiry: string | null;
  medical_card_expiry: string | null;
  hire_date: string | null;
  status: "active" | "inactive";
}

export interface CdlScan {
  source: "barcode" | "ocr" | "ai";
  first_name: string | null;
  last_name: string | null;
  cdl_number: string | null;
  cdl_state: string | null;
  cdl_expiry: string | null;
  license_class: string | null;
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
