import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { CODE_NAMES, locale, t } from "./i18n";
export { niceDate } from "./i18n";

export const cn = (...a) => twMerge(clsx(a));

export const rupees = (n) =>
  n === null || n === undefined ? "-" : "Rs.\u00a0" + Math.round(n).toLocaleString("en-IN");   // Indian digit grouping in every language (the space does not break a line)

export const label = (s) => {
  const plain = (s || "").replace(/_/g, " ");
  return t((/^[A-Z0-9 ]+$/.test(plain) ? plain.toLowerCase() : plain).replace(/^./, (c) => c.toUpperCase()));
};

/** A rule or flag code (R06_ROOM_RENT, FUTURE_DATE) in plain words. */
export const codeName = (code = "") => { const k = code.replace(/^R\d\d_/, ""); return CODE_NAMES[k] ? t(CODE_NAMES[k]) : label(k); };

export const timeAgo = (iso) => {
  const m = Math.round((Date.now() - new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z")) / 60000);
  if (m < 1) return t("just now");
  if (m < 60) return t("{n} min ago", { n: m });
  if (m < 1440) return t("{n} h ago", { n: Math.round(m / 60) });
  return t("{n} d ago", { n: Math.round(m / 1440) });
};

export const isPre = (x) => (x?.claim_type || x) === "preauth";
export const kindLabel = (x) => (isPre(x) ? t("Pre-authorization") : t("Discharge claim"));

export const confTone = (c) => (c >= 0.8 ? "green" : c >= 0.6 ? "amber" : "red");

/** First time the claim reached each stage, read from the audit trail: { stage label: ISO time }. */
export const stageStamps = (audit = []) => {
  const at = (a) => (a.ts.endsWith("Z") || a.ts.includes("+") ? a.ts : a.ts + "Z");
  const sorted = [...audit].sort((x, y) => new Date(at(x)) - new Date(at(y)));
  const first = (pred) => { const a = sorted.find(pred); return a ? at(a) : undefined; };
  const reached = (...states) => first((a) => (a.action === undefined || a.action === "state_change") && states.includes(a.after ?? a.state));   // audit rows or the hospital's {ts, state} history
  // after an appeal the claim is decided a second time: show the latest decision, and none while the appeal is open
  const last = sorted.filter((a) => (a.action === undefined || a.action === "state_change") && ["APPROVED", "REJECTED", "REVIEWER_QUEUE"].includes(a.after ?? a.state)).pop();
  const decision = last && (last.after ?? last.state) !== "REVIEWER_QUEUE" ? at(last) : undefined;
  return {
    Submitted: sorted[0] ? at(sorted[0]) : undefined,
    "Documents check": reached("DOCS_CHECK"),
    Reviewer: reached("REVIEWER_QUEUE"),
    Decision: decision,
    "Authorization decision": decision,
    Settlement: reached("SETTLEMENT"),
  };
};

export const shortStamp = (iso) =>
  iso ? new Date(iso).toLocaleString(locale(), { day: "2-digit", month: "short", hour: "numeric", minute: "2-digit" }) : "";

/** 95 -> "1 h 35 min" */
export const minutesText = (m) => (m == null ? "-" : m < 60 ? t("{n} min", { n: Math.round(m) }) : m < 2880 ? t("{h} h {m} min", { h: Math.floor(m / 60), m: Math.round(m % 60) }) : t("{n} days", { n: Math.round(m / 1440) }));

/** Countdown to a deadline: { text, overdue, soon }. `soonHours` is how close counts as soon. */
export const dueLabel = (iso, soonHours = 24) => {
  if (!iso) return null;
  const hrs = (new Date(iso) - new Date()) / 3600000;
  const abs = Math.abs(hrs);
  const span = abs >= 48 ? t("{n} days", { n: Math.round(abs / 24) }) : abs >= 1 ? t("{n} h", { n: Math.round(abs) }) : t("{n} min", { n: Math.max(1, Math.round(abs * 60)) });
  return hrs < 0 ? { text: t("Overdue by {span}", { span }), overdue: true } : { text: t("Due in {span}", { span }), overdue: false, soon: hrs < soonHours };
};

/** Best guess at what a file is from its name, so a checklist can tick itself. The server still reads the content. */
export const guessDoc = (name = "") => {
  const n = name.toLowerCase();
  if (/(pre[-_ ]?auth|authori[sz]ation)/.test(n)) return "preauth_form";
  if (/(discharge)/.test(n)) return "discharge_summary";
  if (/(bill|invoice|receipt)/.test(n)) return "bill";
  if (/(id[-_ .]|id$|aadhaar|aadhar|pan|passport|proof|photo)/.test(n)) return "id_proof";
  if (/(prescription|rx)/.test(n)) return "prescription";
  if (/(lab|report|scan|mri|xray|x-ray|pathology)/.test(n)) return "lab_report";
  if (/(policy|schedule)/.test(n)) return "policy";
  return null;
};
