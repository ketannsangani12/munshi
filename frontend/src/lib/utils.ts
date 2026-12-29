import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Merge conditional class names and resolve Tailwind conflicts. Used by every UI primitive. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/** Today's date as a local (not UTC) "yyyy-MM-dd" string, matching the backend's DateField serialization. */
export function todayIso(timeZone?: string): string {
  const now = new Date();
  if (timeZone) {
    const parts = new Intl.DateTimeFormat("en", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(now);
    return ["year", "month", "day"]
      .map((type) => parts.find((part) => part.type === type)?.value)
      .join("-");
  }
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

/**
 * A "yyyy-MM-dd" business date as "dd/mm/yyyy" — read straight from the
 * string, so no timezone can shift it a day.
 */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split("-");
  return year && month && day ? `${day}/${month}/${year}` : iso;
}

/** A timestamp as "dd/mm/yyyy, h:mm am/pm" in local time. */
export function formatDateTime(iso: string, timeZone?: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const time = new Intl.DateTimeFormat("en-IN", { timeStyle: "short", timeZone }).format(date);
  if (timeZone) {
    const localDate = new Intl.DateTimeFormat("en-GB", { dateStyle: "short", timeZone }).format(
      date,
    );
    return `${localDate}, ${time}`;
  }
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${date.getFullYear()}, ${time}`;
}
