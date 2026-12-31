import type { EvidenceOut } from "../types/api";

export function formatDate(e: Pick<EvidenceOut, "published_at" | "date_precision">): string | null {
  if (!e.published_at) return null;
  const d = new Date(e.published_at);
  const opts: Intl.DateTimeFormatOptions =
    e.date_precision === "MONTH" ? { month: "short", year: "numeric", timeZone: "UTC" }
    : e.date_precision === "DATETIME" ? { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC", timeZoneName: "short" }
    : { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" };
  return d.toLocaleString("en-GB", opts);
}

export const safeHttpUrl = (u: string | null): string | null => (u && /^https?:\/\//i.test(u) ? u : null);
