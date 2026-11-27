import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...a) => twMerge(clsx(a));

export const rupees = (n) =>
  n === null || n === undefined ? "-" : "Rs. " + Math.round(n).toLocaleString("en-IN");

export const label = (s) => (s || "").replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

export const timeAgo = (iso) => {
  const m = Math.round((Date.now() - new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z")) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  if (m < 1440) return `${Math.round(m / 60)} h ago`;
  return `${Math.round(m / 1440)} d ago`;
};

export const isPre = (x) => (x?.claim_type || x) === "preauth";
export const kindLabel = (x) => (isPre(x) ? "Pre-authorization" : "Discharge claim");

export const confTone = (c) => (c >= 0.8 ? "green" : c >= 0.6 ? "amber" : "red");
