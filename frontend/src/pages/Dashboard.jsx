import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp, CheckCircle2, AlarmClock, ChevronLeft, ChevronRight, ClipboardCheck, Download, Hourglass, Inbox, Layers, Search, ShieldAlert, SlidersHorizontal, X, XCircle } from "lucide-react";
import { api, insurerAuth } from "../lib/api";
import { cn, kindLabel, label, niceDate, rupees, timeAgo } from "../lib/utils";
import { Badge, Button, Card } from "../components/ui/ui";
import { ConfChip, ErrorBox, RecBadge, StatTile, StateBadge, TimeLimit } from "../components/shared";
import DatePicker from "../components/DatePicker";
import { t, tx } from "../lib/i18n";

const TILE_ICONS = { decision: ClipboardCheck, late: AlarmClock, risk: ShieldAlert, hospital: Hourglass, approved: CheckCircle2, rejected: XCircle };

// ---------------------------------------------------------------- filter model
const HIGH = 0.4;   // same threshold the server uses for the approval confirmation
const GROUPS = {
  decision: { label: "Needs a decision", tone: "amber", test: (c) => c.state === "REVIEWER_QUEUE" },
  late: { label: "Past the time limit", tone: "red", test: (c) => c.state === "REVIEWER_QUEUE" && !!c.sla_due_at && new Date(c.sla_due_at) < new Date() },
  risk: { label: "High risk", tone: "red", test: (c) => c.risk_score > HIGH },
  hospital: { label: "Waiting on hospital", tone: "orange", test: (c) => ["AWAITING_HOSPITAL", "INCOMPLETE", "QUERY_RAISED"].includes(c.state) },
  approved: { label: "Approved / settled", tone: "green", test: (c) => ["APPROVED", "SETTLEMENT"].includes(c.state) },
  rejected: { label: "Rejected", tone: "red", test: (c) => c.state === "REJECTED" },
};
const STATES = ["SUBMITTED", "DOCS_CHECK", "INCOMPLETE", "AWAITING_HOSPITAL", "AI_REVIEW", "REVIEWER_QUEUE", "QUERY_RAISED", "APPROVED", "SETTLEMENT", "REJECTED"];
const RECS = { APPROVE: "Approve", PARTIAL: "Partial payment", QUERY: "Query hospital", REJECT: "Reject", REIMBURSEMENT: "Reimbursement" };
const RISKS = { high: "High (above 40%)", medium: "Medium (20% to 40%)", low: "Low (under 20%)" };
const DATE_FIELDS = { updated: "Last updated", submitted: "Date submitted", admission: "Admission date" };
const SORTS = {
  priority: "Needs a decision first, newest on top",
  due_asc: "Time limit: soonest first",
  risk_desc: "Risk: high to low", risk_asc: "Risk: low to high",
  conf_asc: "Confidence: lowest first", conf_desc: "Confidence: highest first",
  updated_desc: "Recently updated", updated_asc: "Oldest update",
  billed_desc: "Billed amount: high to low", billed_asc: "Billed amount: low to high",
  patient_asc: "Patient name: A to Z", patient_desc: "Patient name: Z to A",
  id_desc: "Claim number: newest",
};
const DEFAULTS = { q: "", status: "all", rec: "", kind: "", hosp: "", risk: "", conf: "", df: "updated", from: "", to: "", min: "", max: "", sort: "priority" };

const localDay = (iso) => (iso ? new Date(iso).toLocaleDateString("en-CA") : "");
const dayOf = (c, f) => (f === "admission" ? c.admission_date || "" : localDay(f === "submitted" ? c.submitted_at : c.updated_at));
const isoDaysAgo = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return d.toLocaleDateString("en-CA"); };
const riskLevel = (r) => (r > HIGH ? "high" : r >= 0.2 ? "medium" : "low");

function matchesStatus(c, status) {
  if (status === "all") return true;
  return GROUPS[status] ? GROUPS[status].test(c) : c.state === status;
}

function applyFilters(claims, f) {
  const terms = f.q.toLowerCase().split(/\s+/).filter(Boolean);
  return claims.filter((c) => {
    if (!matchesStatus(c, f.status)) return false;
    if (f.rec && c.recommendation !== f.rec) return false;
    if (f.kind && c.claim_type !== f.kind) return false;
    if (f.hosp && c.hospital !== f.hosp) return false;
    if (f.risk && riskLevel(c.risk_score) !== f.risk) return false;
    if (f.conf === "low" && c.confidence >= 0.8) return false;
    if (terms.length) {
      const hay = [c.patient, c.policy_no, `#${c.id}`, String(c.id), c.hospital, c.procedure, c.pending_action, c.owner, c.appeal && "appeal"].join(" ").toLowerCase();
      if (!terms.every((t) => hay.includes(t))) return false;
    }
    if (f.from || f.to) {
      const d = dayOf(c, f.df);
      if (!d || (f.from && d < f.from) || (f.to && d > f.to)) return false;
    }
    const amt = c.claim_type === "preauth" ? c.estimated_cost : c.billed;
    if (f.min !== "" && (amt ?? 0) < Number(f.min)) return false;
    if (f.max !== "" && (amt ?? 0) > Number(f.max)) return false;
    return true;
  });
}

function sortClaims(list, sort) {
  const by = (fn, dir = 1) => (a, b) => { const x = fn(a), y = fn(b); return (x < y ? -1 : x > y ? 1 : 0) * dir; };
  const amt = (c) => (c.claim_type === "preauth" ? c.estimated_cost : c.billed) ?? -1;
  const cmp = {
    priority: (a, b) => ((b.state === "REVIEWER_QUEUE") - (a.state === "REVIEWER_QUEUE")) || by((c) => c.updated_at, -1)(a, b) || by((c) => c.id, -1)(a, b),   // newest first within each group
    due_asc: by((c) => (c.state === "REVIEWER_QUEUE" && c.sla_due_at ? new Date(c.sla_due_at).getTime() : Infinity)),
    risk_desc: by((c) => c.risk_score, -1), risk_asc: by((c) => c.risk_score),
    conf_asc: by((c) => c.confidence), conf_desc: by((c) => c.confidence, -1),
    updated_desc: by((c) => c.updated_at, -1), updated_asc: by((c) => c.updated_at),
    billed_desc: by(amt, -1), billed_asc: by((c) => (amt(c) < 0 ? Infinity : amt(c))),
    patient_asc: by((c) => (c.patient || "").toLowerCase()), patient_desc: by((c) => (c.patient || "").toLowerCase(), -1),
    id_desc: by((c) => c.id, -1),
  }[sort];
  return [...list].sort(cmp);
}

function toCsv(rows) {
  const head = ["Claim", "Type", "Patient", "Policy", "Hospital", "Status", "Owner", "AI says", "Risk %", "Confidence %", "Amount (Rs)", "Last updated"];
  const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = rows.map((c) => [c.id, kindLabel(c), c.patient, c.policy_no, c.hospital, label(c.state), c.owner, t(RECS[c.recommendation] || ""),
    Math.round(c.risk_score * 100), Math.round(c.confidence * 100), c.claim_type === "preauth" ? c.estimated_cost : c.billed, c.updated_at].map(esc).join(","));
  return [head.map(esc).join(","), ...lines].join("\n");
}

export const RiskChip = ({ value }) => {
  const lvl = riskLevel(value);
  const tone = { high: "bg-red-50 text-red-700 ring-red-200", medium: "bg-amber-50 text-amber-800 ring-amber-200", low: "bg-emerald-50 text-emerald-700 ring-emerald-200" }[lvl];
  return <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", tone)}>{lvl === "high" && <ShieldAlert size={11} />}{Math.round(value * 100)}%</span>;
};

// ---------------------------------------------------------------- page
export default function Dashboard() {
  const nav = useNavigate();
  const me = insurerAuth.get();
  const [sp, setSp] = useSearchParams();
  const f = useMemo(() => ({ ...DEFAULTS, ...Object.fromEntries(sp) }), [sp]);
  const [claims, setClaims] = useState(null);
  const [error, setError] = useState(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [more, setMore] = useState(false);

  useEffect(() => {
    api.claims().then(setClaims).catch(setError);
    const t = setInterval(() => api.claims().then(setClaims).catch(() => {}), 10000);   // pick up newly raised claims
    return () => clearInterval(t);
  }, []);
  useEffect(() => { setPage(1); }, [sp, pageSize]);

  const set = (patch) => {
    const next = { ...f, ...patch };
    const p = {};
    Object.entries(next).forEach(([k, v]) => { if (v !== DEFAULTS[k]) p[k] = v; });   // tidy, shareable URL
    setSp(p, { replace: true });
  };
  const clearAll = () => setSp({}, { replace: true });

  const all = claims || [];
  const filtered = useMemo(() => sortClaims(applyFilters(all, f), f.sort), [all, f]);
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const view = filtered.slice((page - 1) * pageSize, page * pageSize);
  const counts = Object.fromEntries(Object.entries(GROUPS).map(([k, g]) => [k, all.filter(g.test).length]));
  const hospitals = [...new Set(all.map((c) => c.hospital).filter(Boolean))].sort();

  const active = [];
  if (f.q) active.push(["q", t("Search: “{q}”", { q: f.q })]);
  if (f.status !== "all") active.push(["status", t("Status: {name}", { name: GROUPS[f.status]?.label ? t(GROUPS[f.status].label) : label(f.status) })]);
  if (f.rec) active.push(["rec", t("AI says: {name}", { name: t(RECS[f.rec]) })]);
  if (f.kind) active.push(["kind", t("Type: {name}", { name: kindLabel(f.kind) })]);
  if (f.hosp) active.push(["hosp", t("Hospital: {name}", { name: f.hosp.split(",")[0] })]);
  if (f.risk) active.push(["risk", t("Risk: {name}", { name: t(RISKS[f.risk]) })]);
  if (f.conf) active.push(["conf", t("Confidence under 80%")]);
  if (f.from || f.to) active.push(["date", t("{field}: {from} → {to}", { field: t(DATE_FIELDS[f.df]), from: f.from ? niceDate(f.from) : t("any"), to: f.to ? niceDate(f.to) : t("any") })]);
  if (f.min !== "" || f.max !== "") active.push(["amount", t("Amount: {from} – {to}", { from: f.min !== "" ? rupees(+f.min) : t("any"), to: f.max !== "" ? rupees(+f.max) : t("any") })]);
  const dropChip = (k) => set(k === "date" ? { from: "", to: "", df: "updated" } : k === "amount" ? { min: "", max: "" } : { [k]: DEFAULTS[k] });

  const headSort = (asc, desc) => () => set({ sort: f.sort === asc ? desc : asc });
  const arrow = (asc, desc) => (f.sort === asc ? <ArrowUp size={12} /> : f.sort === desc ? <ArrowDown size={12} /> : null);
  const download = () => {
    const url = URL.createObjectURL(new Blob([toCsv(filtered)], { type: "text/csv" }));
    Object.assign(document.createElement("a"), { href: url, download: "claims.csv" }).click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">{t("Review queue")}</h1>
        <p className="text-sm text-slate-500">{t("Claims insured by ")}<b className="text-slate-700">{me?.provider_name}</b></p>
      </div>
      <ErrorBox error={error} retry={!claims} />

      <div className="no-scrollbar -mx-4 flex gap-2 overflow-x-auto px-4 pb-1 pt-1 max-sm:[&>*]:w-28 max-sm:[&>*]:shrink-0 sm:mx-0 sm:grid sm:grid-cols-4 sm:gap-3 sm:p-0 lg:grid-cols-7">
        <StatTile icon={Layers} active={f.status === "all"} onClick={() => set({ status: "all" })} value={all.length} label={t("All claims")} />
        {Object.entries(GROUPS).map(([k, g]) => (
          <StatTile key={k} icon={TILE_ICONS[k]} active={f.status === k} tone={g.tone} value={counts[k]} label={t(g.label)}
            share={all.length ? counts[k] / all.length : 0} pulse={k === "decision" && counts[k] > 0}
            onClick={() => set({ status: f.status === k ? "all" : k })} />
        ))}
      </div>

      <Card>
        <div className="space-y-3 border-b border-slate-100 p-4">
          <div className="flex flex-wrap gap-3">
            <div className="relative min-w-60 flex-1">
              <Search size={16} className="absolute left-3 top-2.5 text-slate-500" />
              <input value={f.q} onChange={(e) => set({ q: e.target.value })} aria-label={t("Search claims")} placeholder={t("Search patient, policy number, claim #, hospital, procedure...")}
                className="h-9 w-full rounded-lg border border-slate-300 pl-9 pr-8 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100" />
              {f.q && <button onClick={() => set({ q: "" })} className="absolute right-2 top-2.5 text-slate-500 hover:text-slate-600"><X size={15} /></button>}
            </div>
            <div className={cn("flex-wrap gap-3 sm:contents", more ? "flex w-full" : "hidden")}>
            <select aria-label={t("Status")} value={GROUPS[f.status] ? "" : f.status === "all" ? "" : f.status} onChange={(e) => set({ status: e.target.value || "all" })}
              className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm" title={t("Exact status")}>
              <option value="">{GROUPS[f.status] ? t(GROUPS[f.status].label) : t("Any status")}</option>
              {STATES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
            </select>
            <select aria-label={t("AI recommendation")} value={f.rec} onChange={(e) => set({ rec: e.target.value })} className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm" title={t("What the AI recommends")}>
              <option value="">{t("AI says: any")}</option>
              {Object.entries(RECS).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
            </select>
            <select aria-label={t("Sort by")} value={f.sort} onChange={(e) => set({ sort: e.target.value })} className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm" title={t("Sort")}>
              {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
            </select>
            </div>
            <Button variant={more ? "default" : "outline"} onClick={() => setMore(!more)}><SlidersHorizontal size={15} />{t(" Filters")}</Button>
          </div>

          {more && (
            <div className="grid grid-cols-1 gap-4 rounded-lg bg-slate-50 p-4 md:grid-cols-3">
              <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{t("Risk and confidence")}</div>
                <select aria-label={t("Risk")} value={f.risk} onChange={(e) => set({ risk: e.target.value })} className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2 text-sm">
                  <option value="">{t("Any risk")}</option>
                  {Object.entries(RISKS).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
                </select>
                <select aria-label={t("Confidence")} value={f.conf} onChange={(e) => set({ conf: e.target.value })} className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2 text-sm">
                  <option value="">{t("Any confidence")}</option>
                  <option value="low">{t("Confidence under 80% (needs a careful look)")}</option>
                </select>
              </div>
              <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{t("Claim")}</div>
                <select aria-label={t("Claim type")} value={f.kind} onChange={(e) => set({ kind: e.target.value })} className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2 text-sm">
                  <option value="">{t("Pre-authorizations and discharge claims")}</option>
                  <option value="preauth">{t("Pre-authorizations only")}</option>
                  <option value="discharge">{t("Discharge claims only")}</option>
                </select>
                <select aria-label={t("Hospital")} value={f.hosp} onChange={(e) => set({ hosp: e.target.value })} className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2 text-sm">
                  <option value="">{t("All hospitals")}</option>
                  {hospitals.map((h) => <option key={h} value={h}>{h}</option>)}
                </select>
                <div className="flex items-center gap-2">
                  <input type="number" min="0" placeholder={t("Min Rs")} value={f.min} onChange={(e) => set({ min: e.target.value })} className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2 text-sm" />
                  <span className="text-slate-500">{t("to")}</span>
                  <input type="number" min="0" placeholder={t("Max Rs")} value={f.max} onChange={(e) => set({ max: e.target.value })} className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2 text-sm" />
                </div>
              </div>
              <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{t("Date range")}</div>
                <select aria-label={t("Date range")} value={f.df} onChange={(e) => set({ df: e.target.value })} className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2 text-sm">
                  {Object.entries(DATE_FIELDS).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
                </select>
                <div className="flex items-center gap-2">
                  <DatePicker size="sm" label={t("From date")} placeholder={t("From")} value={f.from} max={f.to || undefined} onChange={(v) => set({ from: v })} className="w-full" />
                  <span className="text-slate-500">{t("to")}</span>
                  <DatePicker size="sm" label={t("To date")} placeholder={t("To")} value={f.to} min={f.from || undefined} onChange={(v) => set({ to: v })} className="w-full" />
                </div>
                <div className="flex flex-wrap gap-2">
                  {[["Today", 0], ["Last 7 days", 7], ["Last 30 days", 30]].map(([l, n]) => (
                    <button key={l} onClick={() => set({ from: isoDaysAgo(n), to: isoDaysAgo(0) })} className="rounded-full bg-white px-2.5 py-1 text-xs text-slate-600 ring-1 ring-slate-300 hover:bg-teal-50">{t(l)}</button>
                  ))}
                  <button onClick={() => set({ from: "", to: "" })} className="rounded-full px-2.5 py-1 text-xs text-slate-500 hover:underline">{t("Any time")}</button>
                </div>
              </div>
            </div>
          )}

          {active.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-slate-500">{t("Filters:")}</span>
              {active.map(([k, l]) => (
                <span key={k} className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2.5 py-1 text-teal-800 ring-1 ring-teal-200">
                  {l}<button onClick={() => dropChip(k)} className="hover:text-red-600"><X size={12} /></button>
                </span>
              ))}
              <button onClick={clearAll} className="text-slate-500 underline hover:text-slate-800">{t("Clear all")}</button>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-xs text-slate-500">
          <span>{claims ? <><b className="text-slate-700">{filtered.length}</b>{t(" of {length} claims", { length: all.length })}</> : t("Loading...")}</span>
          <Button variant="ghost" size="sm" onClick={download} disabled={!filtered.length}><Download size={13} />{t(" Export CSV")}</Button>
        </div>

        {!claims && !error ? (
          <div className="space-y-3 p-4">{[...Array(5)].map((_, i) => <div key={i} className="h-10 animate-pulse rounded-lg bg-slate-100" />)}</div>
        ) : !claims ? (
          <p className="p-8 text-center text-sm text-slate-500">{t("Claims could not be loaded. Is the backend running on port 8000?")}</p>
        ) : all.length === 0 ? (
          <Empty icon={Inbox} title={t("No claims for {v0} yet", { v0: me?.provider_short })} text={t("Hospitals raise claims from their portal. They appear here as soon as they are processed.")} />
        ) : filtered.length === 0 ? (
          <Empty icon={Search} title={t("No claims match these filters")} text={t("Try a different search term or widen the filters.")}>
            <Button variant="outline" onClick={clearAll}>{t("Clear all filters")}</Button>
          </Empty>
        ) : (
          <>
          {/* phones and tablets: one card per claim, the whole card opens it */}
          <ul className="grid grid-cols-1 gap-3 border-t border-slate-100 p-3 sm:grid-cols-2 lg:hidden">
            {view.map((c) => (
              <li key={c.id}>
                <Link to={`/claims/${c.id}`} aria-label={`${t("Open claim {id}", { id: c.id })}: ${c.patient || ""}`} className="flex h-full flex-col gap-2 rounded-xl border border-slate-200 bg-white p-4 transition hover:border-teal-300 hover:shadow-md">
                  <span className="flex items-start justify-between gap-2">
                    <span className="min-w-0"><span className="block truncate font-semibold text-slate-900">{c.patient || t("Unknown patient")}</span>
                      <span className="block truncate text-xs text-slate-600">#{c.id} · {kindLabel(c)}</span></span>
                    <StateBadge state={c.state} />
                  </span>
                  <span className="truncate text-xs text-slate-600">{c.hospital}</span>
                  <span className="mt-auto flex flex-wrap items-center gap-1.5">
                    {c.recommendation && <RecBadge rec={c.recommendation} />}
                    {c.recommendation && <RiskChip value={c.risk_score} />}
                    {c.appeal === "open" && <Badge tone="blue">{t("Appeal")}</Badge>}
                    <TimeLimit claim={c} />
                  </span>
                  <span className="flex justify-between gap-2 text-xs text-slate-600"><b className="tabular text-slate-800">{rupees(c.claim_type === "preauth" ? c.estimated_cost : c.billed)}</b><span>{timeAgo(c.updated_at)}</span></span>
                </Link>
              </li>
            ))}
          </ul>
          <div className="hidden overflow-x-auto lg:block">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="border-y border-slate-100 bg-slate-50/60 text-xs uppercase text-slate-500">
                <tr>
                  <Th onClick={() => set({ sort: "id_desc" })}>#</Th>
                  <Th onClick={headSort("patient_asc", "patient_desc")} icon={arrow("patient_asc", "patient_desc")}>{t("Patient")}</Th>
                  <Th className="hidden lg:table-cell">{t("Hospital")}</Th>
                  <Th>{t("Status")}</Th>
                  <Th className="hidden sm:table-cell">{t("AI says")}</Th>
                  <Th className="hidden sm:table-cell" onClick={headSort("risk_desc", "risk_asc")} icon={arrow("risk_desc", "risk_asc")}>{t("Risk")}</Th>
                  <Th className="hidden md:table-cell" onClick={headSort("conf_asc", "conf_desc")} icon={arrow("conf_asc", "conf_desc")}>{t("Conf.")}</Th>
                  <Th className="hidden sm:table-cell" onClick={headSort("updated_desc", "updated_asc")} icon={arrow("updated_desc", "updated_asc")}>{t("Updated")}</Th>
                </tr>
              </thead>
              <tbody>
                {view.map((c) => (
                  <tr key={c.id} onClick={() => nav(`/claims/${c.id}`)} className="cursor-pointer border-b border-slate-100 hover:bg-teal-50/40">
                    <td className="px-2 py-3 font-medium sm:px-4"><Link to={`/claims/${c.id}`} onClick={(e) => e.stopPropagation()} aria-label={t("Open claim {id}", { id: c.id })} className="-m-2 inline-flex min-h-10 min-w-10 items-center p-2 text-teal-700 underline-offset-2 hover:underline">{c.id}</Link>{c.claim_type === "preauth" && <div className="text-[10px] font-semibold uppercase tracking-wide text-sky-700">{t("Pre-auth")}</div>}{c.appeal === "open" && <div className="mt-0.5"><Badge tone="blue">{t("Appeal")}</Badge></div>}</td>
                    <td className="px-2 py-3 sm:px-3"><div className="font-medium">{c.patient || "-"}</div><div className="text-xs text-slate-500">{c.policy_no}</div>{c.recommendation && <div className="mt-1 flex flex-wrap gap-1 sm:hidden"><RecBadge rec={c.recommendation} /><RiskChip value={c.risk_score} /></div>}</td>
                    <td className="hidden max-w-48 px-3 py-3 xl:max-w-80 text-slate-600 lg:table-cell"><div className="truncate" title={c.hospital}>{c.hospital}</div></td>
                    <td className="px-2 py-3 sm:px-3"><StateBadge state={c.state} /><div className="mt-1 hidden max-w-32 truncate text-xs text-slate-500 sm:block sm:max-w-56 xl:max-w-96" title={tx(c.pending_action)}>{t(c.owner)}: {tx(c.pending_action)}</div><TimeLimit claim={c} className="mt-1" /></td>
                    <td className="hidden px-3 py-3 sm:table-cell">{c.recommendation && <RecBadge rec={c.recommendation} />}</td>
                    <td className="hidden px-3 py-3 sm:table-cell">{c.recommendation && <RiskChip value={c.risk_score} />}</td>
                    <td className="hidden px-3 py-3 md:table-cell">{c.recommendation && <ConfChip value={c.confidence} />}</td>
                    <td className="hidden px-3 py-3 text-xs text-slate-500 sm:table-cell" title={new Date(c.updated_at).toLocaleString()}>{timeAgo(c.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}

        {filtered.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs text-slate-500">
            <label className="flex items-center gap-2">{t("Rows")}<select aria-label={t("Rows per page")} value={pageSize} onChange={(e) => setPageSize(+e.target.value)} className="h-8 rounded-lg border border-slate-300 bg-white px-2">
                {[10, 25, 50].map((n) => <option key={n}>{n}</option>)}
              </select>
            </label>
            <div className="flex items-center gap-2">
              <span>{t("Page {v1} of {pages}", { v1: Math.min(page, pages), pages })}</span>
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft size={14} /></Button>
              <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)}><ChevronRight size={14} /></Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}

const Th = ({ children, onClick, icon, className }) => (
  <th className={cn("px-2 py-2 font-medium sm:px-3 sm:first:px-4", className)}>
    {onClick ? <button onClick={onClick} className="inline-flex items-center gap-1 uppercase hover:text-slate-700">{children}{icon}</button> : children}
  </th>
);

const Empty = ({ icon: Icon, title, text, children }) => (
  <div className="flex flex-col items-center gap-2 px-6 py-14 text-center">
    <Icon size={34} className="text-slate-300" />
    <h3 className="font-semibold text-slate-700">{title}</h3>
    <p className="max-w-sm text-sm text-slate-500">{text}</p>
    {children && <div className="pt-2">{children}</div>}
  </div>
);
