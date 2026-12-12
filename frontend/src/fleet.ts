import type { ChecklistStatus, Driver, DriverStatus, PermitKind } from "./types";

/** The hiring checklist, in the order a driver goes through it. */
export const CHECKLIST = [
  { key: "paperwork_status", label: "Signed paperwork", short: "Paperwork", done: "Signed" },
  { key: "drug_test_status", label: "Pre-employment drug test", short: "Drug test", done: "Negative" },
  { key: "clearinghouse_status", label: "Clearinghouse query", short: "Clearinghouse", done: "Completed" },
  { key: "mvr_status", label: "MVR", short: "MVR", done: "On file" },
] as const;

export type ChecklistKey = (typeof CHECKLIST)[number]["key"];

export function statusLabel(status: ChecklistStatus | null, done: string): string {
  if (status === "done") return done;
  if (status === "waiting") return "Waiting for driver";
  if (status === "na") return "Not needed";
  return "Not started";
}

/** What's still open on a driver's checklist. */
export function checklistGaps(d: Driver): { waiting: string[]; missing: string[] } {
  const waiting: string[] = [];
  const missing: string[] = [];
  for (const item of CHECKLIST) {
    const s = d[item.key];
    if (s === "waiting") waiting.push(item.short);
    else if (!s) missing.push(item.short);
  }
  return { waiting, missing };
}

export const DRIVER_STATUS_LABEL: Record<DriverStatus, string> = {
  active: "Active",
  inactive: "Inactive",
  terminated: "Terminated",
};

/** State permits and accounts, in the order shown. */
export const PERMITS: { kind: PermitKind; label: string; numberLabel?: string }[] = [
  { kind: "ifta", label: "IFTA decals" },
  { kind: "ny_hut", label: "NY HUT", numberLabel: "Certificate #" },
  { kind: "kyu", label: "KYU", numberLabel: "KYU #" },
  { kind: "nm", label: "NM permit", numberLabel: "Permit #" },
  { kind: "or", label: "Oregon permit", numberLabel: "Account #" },
  { kind: "ct", label: "CT highway fee", numberLabel: "Account #" },
  { kind: "carb", label: "CARB", numberLabel: "Vehicle ID" },
  { kind: "prepass", label: "PrePass", numberLabel: "Transponder #" },
];

export const PERMIT_LABEL = Object.fromEntries(PERMITS.map((p) => [p.kind, p.label])) as Record<PermitKind, string>;
