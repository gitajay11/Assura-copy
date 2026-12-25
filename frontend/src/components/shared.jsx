import { useEffect, useState } from "react";
import { AlertCircle, Check, CircleDot, Clock, Inbox, Loader2, X } from "lucide-react";
import { Badge } from "./ui/ui";
import { cn, confTone, dueLabel, label, shortStamp } from "../lib/utils";
import { pretty, t } from "../lib/i18n";

const TILE_TONES = {
  slate: { text: "text-slate-900", chip: "bg-slate-100 text-slate-600", bar: "bg-slate-400" },
  orange: { text: "text-orange-700", chip: "bg-orange-50 text-orange-600", bar: "bg-orange-500" },
  amber: { text: "text-amber-700", chip: "bg-amber-50 text-amber-600", bar: "bg-amber-500" },
  green: { text: "text-emerald-700", chip: "bg-emerald-50 text-emerald-600", bar: "bg-emerald-500" },
  red: { text: "text-red-700", chip: "bg-red-50 text-red-600", bar: "bg-red-500" },
  blue: { text: "text-sky-700", chip: "bg-sky-50 text-sky-600", bar: "bg-sky-500" },
};

/**
 * Summary tile that doubles as a filter button. `share` (0 to 1) draws a bar showing this group's part of all claims;
 * `pulse` draws attention to something waiting on the user.
 */
export const StatTile = ({ value, label: text, sub, icon: Icon, tone = "slate", active, onClick, share, pulse }) => {
  const tn = TILE_TONES[tone] || TILE_TONES.slate;
  const pct = share == null ? null : Math.round(share * 100);
  return (
    <button onClick={onClick} aria-pressed={!!active}
      className={cn("group flex flex-col rounded-xl border bg-white p-2.5 text-left shadow-[0_1px_2px_rgba(15,42,67,0.05)] transition duration-150 hover:-translate-y-0.5 hover:shadow-md sm:p-4",
        active ? "border-teal-500 ring-2 ring-teal-100" : "border-slate-200 hover:border-slate-300")}>
      <div className="flex items-center justify-between gap-2">
        <span className="min-w-0 break-words text-xs font-medium text-slate-600">{text}</span>
        {Icon && <span className={cn("hidden sm:flex h-7 w-7 shrink-0 items-center justify-center rounded-lg", tn.chip)}><Icon size={15} aria-hidden="true" /></span>}
      </div>
      <div className={cn("tabular mt-1 flex items-center gap-2 text-2xl sm:text-3xl font-bold leading-tight", tn.text)}>
        {value}
        {pulse && <span className="relative flex h-2.5 w-2.5" aria-hidden="true"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-orange-400 opacity-60" /><span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-orange-500" /></span>}
      </div>
      <div className="mt-0.5 hidden h-4 truncate sm:block text-xs text-slate-600">{sub}</div>
      <div className="mt-2 hidden h-1.5 rounded-full bg-slate-100 sm:block" aria-hidden={pct == null}>
        {pct != null && <div className={cn("h-1.5 rounded-full transition-[width] duration-500", tn.bar)} style={{ width: `${Math.max(pct, value ? 4 : 0)}%` }} />}
      </div>
      {pct != null && <span className="sr-only">{t("{pct}% of all claims", { pct })}</span>}
    </button>
  );
};

const STEP_DOT = {
  done: "bg-emerald-600 text-white",
  current: "bg-teal-600 text-white ring-4 ring-teal-100",
  todo: "bg-slate-200 text-slate-500",
  rejected: "bg-red-600 text-white",
};
const stepIcon = (s, i) =>
  s.status === "done" ? <Check size={14} aria-hidden="true" /> : s.status === "rejected" ? <X size={14} aria-hidden="true" /> : s.status === "current" ? <CircleDot size={14} aria-hidden="true" /> : <span className="text-xs font-medium">{i + 1}</span>;
const STEP_WORD = { done: "completed", current: "in progress", rejected: "rejected", todo: "not started" };

/**
 * Claim journey. Horizontal from md up (or always, `orientation="horizontal"`), vertical on phones and in narrow side
 * columns (`orientation="vertical"`). `stamps` maps a stage label to when it was reached; `owner` says who has the claim now.
 */
const OWNER_WORD = { "TPA-AI": "Assura AI", Reviewer: "an insurance reviewer", Hospital: "the hospital", Insurer: "the insurer", Patient: "the patient" };
export const Timeline = ({ stages, stamps = {}, owner: rawOwner, orientation = "auto" }) => {
  const owner = t(OWNER_WORD[rawOwner] || rawOwner);
  const stamp = (s) => (s.status === "todo" ? "" : shortStamp(stamps[s.label]));
  const horizontal = (
    <ol className={cn("w-full", orientation === "vertical" ? "hidden" : orientation === "auto" ? "hidden md:flex" : "flex")}>
      {stages.map((s, i) => (
        <li key={s.label} className="relative flex-1 px-1 text-center" aria-current={s.status === "current" ? "step" : undefined}>
          {i < stages.length - 1 && <span aria-hidden="true" className={cn("absolute left-1/2 top-3 h-0.5 w-full -translate-y-1/2", s.status === "done" ? "bg-emerald-400" : "bg-slate-200")} />}
          <span className={cn("relative z-10 mx-auto flex h-6 w-6 items-center justify-center rounded-full", STEP_DOT[s.status])}>{stepIcon(s, i)}</span>
          <p className={cn("mt-2 text-sm leading-tight", s.status === "todo" ? "text-slate-500" : "font-semibold text-slate-900")}>
            {t(s.label)}<span className="sr-only"> ({t(STEP_WORD[s.status])})</span>
          </p>
          {stamp(s) && <p className="mt-0.5 text-xs text-slate-600">{stamp(s)}</p>}
          {s.status === "current" && owner && <p className="mx-auto mt-1.5 w-fit rounded-full bg-teal-50 px-2 py-0.5 text-xs font-medium text-teal-800 ring-1 ring-inset ring-teal-200">{t("With {owner}", { owner })}</p>}
        </li>
      ))}
    </ol>
  );
  const vertical = (
    <ol className={orientation === "horizontal" ? "hidden" : orientation === "auto" ? "md:hidden" : ""}>
      {stages.map((s, i) => (
        <li key={s.label} className="relative flex items-start gap-3 pb-5 last:pb-0" aria-current={s.status === "current" ? "step" : undefined}>
          {i < stages.length - 1 && <span aria-hidden="true" className={cn("absolute left-3 top-6 -ml-px h-[calc(100%-1.5rem)] w-0.5", s.status === "done" ? "bg-emerald-400" : "bg-slate-200")} />}
          <span className={cn("relative z-10 flex h-6 w-6 shrink-0 items-center justify-center rounded-full", STEP_DOT[s.status])}>{stepIcon(s, i)}</span>
          <div className="min-w-0 pt-0.5">
            <p className={cn("text-sm leading-tight", s.status === "todo" ? "text-slate-500" : "font-semibold text-slate-900")}>
              {t(s.label)}<span className="sr-only"> ({t(STEP_WORD[s.status])})</span>
            </p>
            {stamp(s) && <p className="text-xs text-slate-600">{stamp(s)}</p>}
            {s.status === "current" && owner && <p className="mt-1 w-fit rounded-full bg-teal-50 px-2 py-0.5 text-xs font-medium text-teal-800 ring-1 ring-inset ring-teal-200">{t("With {owner}", { owner })}</p>}
          </div>
        </li>
      ))}
    </ol>
  );
  return <nav aria-label={t("Claim progress")}>{horizontal}{vertical}</nav>;
};

const STATE_TONE = {
  SUBMITTED: "slate", DOCS_CHECK: "blue", INCOMPLETE: "orange", AWAITING_HOSPITAL: "orange",
  AI_REVIEW: "blue", REVIEWER_QUEUE: "amber", QUERY_RAISED: "orange",
  APPROVED: "green", SETTLEMENT: "green", REJECTED: "red",
};
export const StateBadge = ({ state }) => <Badge tone={STATE_TONE[state] || "slate"}>{label(state)}</Badge>;

/** Time left for the reviewer to answer: IRDAI allows 1 hour for a pre-authorization and 3 hours for a discharge. Counts down by itself. */
export const TimeLimit = ({ claim, className }) => {
  const [, tick] = useState(0);
  const on = claim.state === "REVIEWER_QUEUE" && claim.sla_due_at;
  useEffect(() => { if (!on) return; const i = setInterval(() => tick((n) => n + 1), 20000); return () => clearInterval(i); }, [on]);
  if (!on) return null;
  const due = dueLabel(claim.sla_due_at, 1);
  const why = claim.appeal === "open" ? t("Appeals are answered within 24 hours.") : claim.claim_type === "preauth" ? t("IRDAI limit: 1 hour to answer a pre-authorization") : t("IRDAI limit: 3 hours to answer a discharge request");
  return <Badge tone={due.overdue ? "red" : due.soon ? "amber" : "slate"} title={why} className={className}><Clock size={11} aria-hidden="true" />{due.text}<span className="sr-only"> ({why})</span></Badge>;
};

export const REC = {
  APPROVE: ["Approve", "green"], AUTO_READY: ["Ready to approve", "green"], PARTIAL: ["Partial payment", "amber"],
  QUERY: ["Query hospital", "orange"], REJECT: ["Reject", "red"], REIMBURSEMENT: ["Reimbursement route", "blue"],
};
export const RecBadge = ({ rec }) => {
  const [name, tone] = REC[rec] || [rec || "-", "slate"];
  return <Badge tone={tone}>{t(name)}</Badge>;
};

export const ConfChip = ({ value }) => (
  <Badge tone={confTone(value)} title={t("AI confidence")}>{Math.round(value * 100)}%</Badge>
);

export const Meter = ({ value, invert = false }) => {
  const good = invert ? 1 - value : value;
  const color = good >= 0.8 ? "bg-emerald-500" : good >= 0.6 ? "bg-amber-500" : "bg-red-500";
  const pct = Math.round(value * 100);
  return (
    <div className="h-2 w-full rounded-full bg-slate-100" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
      <div className={cn("h-2 rounded-full transition-[width] duration-500", color)} style={{ width: `${pct}%` }} />
    </div>
  );
};

/** Vertical progress list; a connector line joins the steps so the journey reads at a glance. */
export const Stages = ({ stages }) => (
  <ol>
    {stages.map((s, i) => (
      <li key={s.label} className="relative flex items-start gap-3 pb-4 last:pb-0" aria-current={s.status === "current" ? "step" : undefined}>
        {i < stages.length - 1 && (
          <span aria-hidden="true" className={cn("absolute left-3 top-6 -ml-px h-[calc(100%-1.5rem)] w-0.5", s.status === "done" ? "bg-emerald-400" : "bg-slate-200")} />
        )}
        <span
          className={cn(
            "relative z-10 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-white",
            s.status === "done" && "bg-emerald-600",
            s.status === "current" && "bg-teal-600 ring-4 ring-teal-100",
            s.status === "todo" && "bg-slate-200",
            s.status === "rejected" && "bg-red-600"
          )}
        >
          {s.status === "done" ? <Check size={14} /> : s.status === "rejected" ? <X size={14} /> : s.status === "current" ? <CircleDot size={14} /> : <span className="text-xs text-slate-500">{i + 1}</span>}
        </span>
        <span className={cn("pt-0.5 text-sm", s.status === "todo" ? "text-slate-500" : "font-medium text-slate-900")}>
          {t(s.label)}
          <span className="sr-only"> ({s.status === "done" ? t("completed") : s.status === "current" ? t("in progress") : s.status === "rejected" ? t("rejected") : t("not started")})</span>
        </span>
      </li>
    ))}
  </ol>
);

export const Loading = ({ text = "Loading..." }) => (
  <div role="status" aria-live="polite" className="flex items-center justify-center gap-2 p-10 text-sm text-slate-600">
    <Loader2 size={18} className="animate-spin text-teal-600" aria-hidden="true" /> {t(text)}
  </div>
);

/** Grey placeholder block shown while data loads, so the layout does not jump. */
export const Skeleton = ({ className }) => <div className={cn("skeleton h-4 w-full", className)} aria-hidden="true" />;

/** `retry` adds a button that loads the page again (for a page that could not load at all). */
export const ErrorBox = ({ error, retry }) =>
  error ? (
    <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
      <AlertCircle size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
      <span className="min-w-0 flex-1">{pretty(String(error.message || error))}</span>
      {retry && <button type="button" onClick={() => window.location.reload()} className="shrink-0 rounded-md px-2 py-1 font-semibold underline hover:bg-red-100">{t("Try again")}</button>}
    </div>
  ) : null;

/** Friendly empty state: says what is missing and, optionally, what to do next. */
export const EmptyState = ({ title, text, action, icon: Icon = Inbox }) => (
  <div className="flex flex-col items-center gap-2 px-4 py-12 text-center">
    <span className="flex h-12 w-12 items-center justify-center rounded-full bg-teal-50 text-teal-600"><Icon size={22} aria-hidden="true" /></span>
    <p className="font-semibold text-slate-900">{title}</p>
    {text && <p className="max-w-sm text-sm text-slate-600">{text}</p>}
    {action}
  </div>
);
