import type { UserRole } from "@/types/auth";
import type { JobWorkAssignment } from "@/types/jobWorkAssignment";
import type { JobWorkEntry } from "@/types/jobWorkEntry";

export function canManageJobWorkProduction(role: UserRole | undefined) {
  return role === "admin" || role === "staff";
}

export function canAssignEntry(entry: JobWorkEntry) {
  return (
    entry.status === "RECEIVED" || entry.status === "ASSIGNED" || entry.status === "IN_PROGRESS"
  );
}

export function hasAssignableQuantity(entry: JobWorkEntry) {
  return canAssignEntry(entry) && Number(entry.unassigned_quantity) > 0;
}

export function canEditAssignment(entry: JobWorkEntry, assignment: JobWorkAssignment) {
  return canAssignEntry(entry) && assignment.status === "ASSIGNED";
}

export function quantityInThousandths(value: string): bigint {
  if (!/^(?:\d+(?:\.\d{0,3})?|\.\d{1,3})$/.test(value)) return 0n;
  const [whole, decimal = ""] = value.split(".");
  return BigInt(whole || "0") * 1000n + BigInt(decimal.padEnd(3, "0"));
}

export function quantityFromThousandths(value: bigint): string {
  const fraction = (value % 1000n).toString().padStart(3, "0");
  return `${value / 1000n}.${fraction}`;
}

export function canEditEntryNotes(entry: JobWorkEntry) {
  return (
    entry.active_assignment_count > 0 && (canAssignEntry(entry) || entry.status === "COMPLETED")
  );
}
