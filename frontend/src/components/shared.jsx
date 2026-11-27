import { Check, CircleDot, X } from "lucide-react";
import { Badge } from "./ui/ui";
import { cn, confTone, label } from "../lib/utils";

const STATE_TONE = {
  SUBMITTED: "slate", DOCS_CHECK: "blue", INCOMPLETE: "orange", AWAITING_HOSPITAL: "orange",
  AI_REVIEW: "blue", REVIEWER_QUEUE: "amber", QUERY_RAISED: "orange",
  APPROVED: "green", SETTLEMENT: "green", REJECTED: "red",
};
export const StateBadge = ({ state }) => <Badge tone={STATE_TONE[state] || "slate"}>{label(state)}</Badge>;

export const REC = {
  APPROVE: ["Approve", "green"], AUTO_READY: ["Ready to approve", "green"], PARTIAL: ["Partial payment", "amber"],
  QUERY: ["Query hospital", "orange"], REJECT: ["Reject", "red"], REIMBURSEMENT: ["Reimbursement route", "blue"],
};
export const RecBadge = ({ rec }) => {
  const [t, tone] = REC[rec] || [rec || "-", "slate"];
  return <Badge tone={tone}>{t}</Badge>;
};

export const ConfChip = ({ value }) => (
  <Badge tone={confTone(value)}>{Math.round(value * 100)}%</Badge>
);

export const Meter = ({ value, invert = false }) => {
  const good = invert ? 1 - value : value;
  const color = good >= 0.8 ? "bg-emerald-500" : good >= 0.6 ? "bg-amber-500" : "bg-red-500";
  return (
    <div className="h-2 w-full rounded-full bg-slate-100">
      <div className={cn("h-2 rounded-full", color)} style={{ width: `${Math.round(value * 100)}%` }} />
    </div>
  );
};

export const Stages = ({ stages }) => (
  <ol className="space-y-3">
    {stages.map((s, i) => (
      <li key={s.label} className="flex items-center gap-3">
        <span
          className={cn(
            "flex h-6 w-6 items-center justify-center rounded-full text-white",
            s.status === "done" && "bg-emerald-500",
            s.status === "current" && "bg-teal-600 ring-4 ring-teal-100",
            s.status === "todo" && "bg-slate-200",
            s.status === "rejected" && "bg-red-500"
          )}
        >
          {s.status === "done" ? <Check size={14} /> : s.status === "rejected" ? <X size={14} /> : s.status === "current" ? <CircleDot size={14} /> : <span className="text-xs text-slate-400">{i + 1}</span>}
        </span>
        <span className={cn("text-sm", s.status === "todo" ? "text-slate-400" : "font-medium text-slate-800")}>{s.label}</span>
      </li>
    ))}
  </ol>
);

export const Loading = ({ text = "Loading..." }) => <p className="p-8 text-center text-sm text-slate-500">{text}</p>;
export const ErrorBox = ({ error }) =>
  error ? <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{String(error.message || error)}</p> : null;
