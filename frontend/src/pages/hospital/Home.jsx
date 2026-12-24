import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertCircle, ArrowDown, ArrowRight, ArrowUp, Banknote, CheckCircle2, ChevronLeft, ChevronRight, Download, FilePlus2, Hourglass, Inbox,
  Layers, Search, SlidersHorizontal, Upload, X, XCircle,
} from "lucide-react";
import { api, auth } from "../../lib/api";
import { cn, dueLabel, kindLabel, label, rupees, timeAgo } from "../../lib/utils";
import { Badge, Button, Card } from "../../components/ui/ui";
import { ErrorBox, StatTile, StateBadge } from "../../components/shared";
import DatePicker from "../../components/DatePicker";
import { locale, t, tx } from "../../lib/i18n";

const TILE_ICONS = { action: AlertCircle, review: Hourglass, approved: CheckCircle2, rejected: XCircle };

// ---------------------------------------------------------------- filter model
const GROUPS = {
  action: { label: "Action required", tone: "orange", test: (c) => c.action_required },
  review: { label: "In review", tone: "amber", test: (c) => ["SUBMITTED", "DOCS_CHECK", "AI_REVIEW", "REVIEWER_QUEUE"].includes(c.state) },
  approved: { label: "Approved / settled", tone: "green", test: (c) => ["APPROVED", "SETTLEMENT"].includes(c.state) },
  rejected: { label: "Rejected", tone: "red", test: (c) => c.state === "REJECTED" },
};
const STATES = ["SUBMITTED", "DOCS_CHECK", "INCOMPLETE", "AWAITING_HOSPITAL", "AI_REVIEW", "REVIEWER_QUEUE", "QUERY_RAISED", "APPROVED", "SETTLEMENT", "REJECTED"];
const DATE_FIELDS = { updated: "Last updated", submitted: "Date submitted", admission: "Admission date" };
const SORTS = {
  priority: "Needs action first",
  updated_desc: "Recently updated",
  updated_asc: "Oldest update",
  admission_desc: "Admission date: newest",
  admission_asc: "Admission date: oldest",
  billed_desc: "Billed amount: high to low",
  billed_asc: "Billed amount: low to high",
  patient_asc: "Patient name: A to Z",
  patient_desc: "Patient name: Z to A",
  id_desc: "Claim number: newest",
};
const DEFAULTS = { q: "", status: "all", df: "updated", from: "", to: "", sort: "priority", min: "", max: "", prov: "", kind: "" };

const localDay = (iso) => (iso ? new Date(iso).toLocaleDateString("en-CA") : "");
const dayOf = (c, field) => (field === "admission" ? c.admission_date || "" : localDay(field === "submitted" ? c.submitted_at : c.updated_at));
const niceDate = (d) => (d ? new Date(d.length === 10 ? d + "T00:00:00" : d).toLocaleDateString(locale(), { day: "2-digit", month: "short", year: "numeric" }) : "-");
const isoDaysAgo = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return d.toLocaleDateString("en-CA"); };

function matchesStatus(c, status) {
  if (status === "all") return true;
  if (GROUPS[status]) return GROUPS[status].test(c);
  return c.state === status;
}

function applyFilters(claims, f) {
  const terms = f.q.toLowerCase().split(/\s+/).filter(Boolean);
  return claims.filter((c) => {
    if (!matchesStatus(c, f.status)) return false;
    if (f.prov && c.provider !== f.prov) return false;
    if (f.kind && c.claim_type !== f.kind) return false;
    if (terms.length) {
      const hay = [c.patient, c.policy_no, `#${c.id}`, String(c.id), c.diagnosis, c.procedure, c.provider_name, c.rejection_headline].join(" ").toLowerCase();
      if (!terms.every((t) => hay.includes(t))) return false;
    }
    if (f.from || f.to) {
      const d = dayOf(c, f.df);
      if (!d || (f.from && d < f.from) || (f.to && d > f.to)) return false;
    }
    if (f.min !== "" && (c.billed ?? 0) < Number(f.min)) return false;
    if (f.max !== "" && (c.billed ?? 0) > Number(f.max)) return false;
    return true;
  });
}

function sortClaims(list, sort) {
  const by = (fn, dir = 1) => (a, b) => { const x = fn(a), y = fn(b); return (x < y ? -1 : x > y ? 1 : 0) * dir; };
  const cmp = {
    priority: (a, b) => (b.action_required - a.action_required) || by((c) => c.updated_at, -1)(a, b),
    updated_desc: by((c) => c.updated_at, -1), updated_asc: by((c) => c.updated_at),
    admission_desc: by((c) => c.admission_date || "", -1), admission_asc: by((c) => c.admission_date || ""),
    billed_desc: by((c) => c.billed ?? -1, -1), billed_asc: by((c) => c.billed ?? Infinity),
    patient_asc: by((c) => (c.patient || "").toLowerCase()), patient_desc: by((c) => (c.patient || "").toLowerCase(), -1),
    id_desc: by((c) => c.id, -1),
  }[sort];
  return [...list].sort(cmp);
}

function toCsv(rows) {
  const head = ["Claim", "Patient", "Policy", "Admission date", "Procedure", "Billed (Rs)", "Status", "Next step", "Last updated"];
  const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = rows.map((c) => [c.id, c.patient, c.policy_no, c.admission_date, c.procedure, c.billed, label(c.state), c.pending_action, c.updated_at].map(esc).join(","));
  return [head.map(esc).join(","), ...lines].join("\n");
}

// ---------------------------------------------------------------- page
export default function HospitalHome() {
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const f = useMemo(() => ({ ...DEFAULTS, ...Object.fromEntries(sp) }), [sp]);
  const [claims, setClaims] = useState(null);
  const [error, setError] = useState(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [more, setMore] = useState(false);

  useEffect(() => { api.hospitalClaims().then(setClaims).catch(setError); }, []);
  useEffect(() => { setPage(1); }, [sp, pageSize]);

  const set = (patch) => {
    const next = { ...f, ...patch };
    const p = {};
    Object.entries(next).forEach(([k, v]) => { if (v !== DEFAULTS[k]) p[k] = v; });   // keep the URL tidy and shareable
    setSp(p, { replace: true });
  };
  const clearAll = () => setSp({}, { replace: true });

  const all = claims || [];
  const filtered = useMemo(() => sortClaims(applyFilters(all, f), f.sort), [all, f]);
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const view = filtered.slice((page - 1) * pageSize, page * pageSize);
  const counts = Object.fromEntries(Object.entries(GROUPS).map(([k, g]) => [k, all.filter(g.test).length]));
  const money = (c) => (c.claim_type === "preauth" ? 0 : c.breakdown?.payable || 0);   // a pre-authorization limit is not money paid
  const insurerPays = all.reduce((s, c) => s + money(c), 0);
  const awaitingPay = all.filter((c) => c.state === "APPROVED").reduce((s, c) => s + money(c), 0);
  const toCollect = all.filter((c) => c.claim_type !== "preauth").reduce((s, c) => s + (c.breakdown?.patient_owes || 0), 0);
  const billedTotal = all.reduce((s, c) => s + (c.claim_type === "preauth" ? 0 : c.billed || 0), 0);
  const shownBilled = filtered.reduce((s, c) => s + (c.billed || 0), 0);
  const shownPays = filtered.reduce((s, c) => s + (c.breakdown?.payable || 0), 0);

  const active = [];
  if (f.q) active.push(["q", t("Search: “{q}”", { q: f.q })]);
  if (f.status !== "all") active.push(["status", t("Status: {name}", { name: GROUPS[f.status]?.label ? t(GROUPS[f.status].label) : label(f.status) })]);
  if (f.from || f.to) active.push(["date", t("{field}: {from} → {to}", { field: t(DATE_FIELDS[f.df]), from: f.from ? niceDate(f.from) : t("any"), to: f.to ? niceDate(f.to) : t("any") })]);
  if (f.min !== "" || f.max !== "") active.push(["amount", t("Billed: {from} – {to}", { from: f.min !== "" ? rupees(+f.min) : t("any"), to: f.max !== "" ? rupees(+f.max) : t("any") })]);
  const providers = [...new Map(all.filter((c) => c.provider).map((c) => [c.provider, c.provider_short])).entries()];
  if (f.kind) active.push(["kind", t("Type: {name}", { name: kindLabel(f.kind) })]);
  if (f.prov) active.push(["prov", t("Provider: {name}", { name: providers.find(([id]) => id === f.prov)?.[1] || f.prov })]);
  const dropChip = (k) => set(k === "date" ? { from: "", to: "", df: "updated" } : k === "amount" ? { min: "", max: "" } : { [k]: DEFAULTS[k] });

  const headSort = (asc, desc) => () => set({ sort: f.sort === asc ? desc : asc });
  const arrow = (asc, desc) => (f.sort === asc ? <ArrowUp size={12} /> : f.sort === desc ? <ArrowDown size={12} /> : null);

  const download = () => {
    const url = URL.createObjectURL(new Blob([toCsv(filtered)], { type: "text/csv" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: "claims.csv" });
    a.click();
    URL.revokeObjectURL(url);
  };

  const todo = all.filter((c) => c.action_required);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{t("Claims dashboard")}</h1>
          <p className="text-sm text-slate-500">{auth.get()?.hospital}</p>
        </div>
        <Link to="/hospital/submit"><Button><FilePlus2 size={16} />{t(" Raise new claim")}</Button></Link>
      </div>
      <ErrorBox error={error} retry={!claims} />

      {/* summary tiles double as quick filters */}
      <div className="grid grid-cols-3 gap-2 sm:gap-3 md:grid-cols-5">
        <StatTile icon={Layers} active={f.status === "all"} onClick={() => set({ status: "all" })} value={all.length} label={t("All claims")} sub={claims ? t("{amt} billed", { amt: rupees(all.reduce((s, c) => s + (c.billed || 0), 0)) }) : ""} />
        {Object.entries(GROUPS).map(([k, g]) => (
          <StatTile key={k} icon={TILE_ICONS[k]} active={f.status === k} tone={g.tone} onClick={() => set({ status: f.status === k ? "all" : k })}
            value={counts[k]} label={t(g.label)} share={all.length ? counts[k] / all.length : 0}
            sub={k === "approved" && counts[k] ? t("{amt} payable", { amt: rupees(insurerPays) }) : ""} pulse={k === "action" && counts[k] > 0} />
        ))}
      </div>

      {todo.length > 0 && f.status !== "action" ? (
        <section aria-labelledby="needs-h" className="fade-up overflow-hidden rounded-xl border border-orange-300 bg-white ring-2 ring-orange-100">
          <div className="flex items-center gap-2 border-b border-orange-200 bg-orange-50 px-4 py-2.5">
            <AlertCircle size={18} className="shrink-0 text-orange-700" aria-hidden="true" />
            <h2 id="needs-h" className="font-semibold text-orange-950">{t("{length} claim{s} waiting on you", { length: todo.length, s: todo.length > 1 ? "s" : "" })}</h2>
            {todo.length > 3 && <button onClick={() => set({ status: "action" })} className="ml-auto rounded-md px-2 py-1 text-sm font-medium text-orange-900 hover:bg-orange-100">{t("Show all {length}", { length: todo.length })}</button>}
          </div>
          <ul className="divide-y divide-slate-100">
            {todo.slice(0, 3).map((c) => {
              const due = dueLabel(c.tracker?.sla_due_at);
              return (
                <li key={c.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                  <div className="min-w-0 flex-1 basis-full sm:basis-0">
                    <p className="font-medium text-slate-900">#{c.id} {c.patient} <span className="font-normal text-slate-600">· {kindLabel(c)}</span></p>
                    <p className="text-sm text-slate-600">{tx(c.pending_action)}</p>
                  </div>
                  {due && <Badge tone={due.overdue ? "red" : due.soon ? "amber" : "slate"}>{due.text}</Badge>}
                  <Link to={`/hospital/claims/${c.id}`}><Button size="sm" variant="warn">{t("Respond ")}<ArrowRight size={14} aria-hidden="true" /></Button></Link>
                </li>
              );
            })}
          </ul>
        </section>
      ) : all.length > 0 && f.status !== "action" ? (
        <div className="flex items-center gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
          <CheckCircle2 size={20} className="shrink-0 text-emerald-600" aria-hidden="true" />
          <span><b>{t("You're all caught up.")}</b>{t(" Nothing is waiting on your hospital right now.")}</span>
        </div>
      ) : null}

      {claims && all.length > 0 && (
        <Card>
          <dl className="grid divide-y divide-slate-100 sm:grid-cols-3 sm:divide-x sm:divide-y-0">
            {[
              [t("Billed to insurers"), rupees(billedTotal), t("discharge claims"), "text-slate-900"],
              [t("Approved for payment"), rupees(insurerPays), awaitingPay ? t("{amt} awaiting settlement", { amt: rupees(awaitingPay) }) : t("all settled"), "text-emerald-700"],
              [t("To collect from patients"), rupees(toCollect), t("their share of approved claims"), "text-slate-900"],
            ].map(([k, v, sub, c]) => (
              <div key={k} className="flex items-start gap-3 px-5 py-4">
                <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-teal-600"><Banknote size={18} aria-hidden="true" /></span>
                <div className="min-w-0">
                  <dt className="text-xs font-medium text-slate-600">{t(k)}</dt>
                  <dd className={cn("tabular text-xl font-bold leading-tight", c)}>{v}</dd>
                  <p className="text-xs text-slate-600">{sub}</p>
                </div>
              </div>
            ))}
          </dl>
        </Card>
      )}

      <Card>
        {/* filter bar */}
        <div className="space-y-3 border-b border-slate-100 p-4">
          <div className="flex flex-wrap gap-3">
            <div className="relative min-w-60 flex-1">
              <Search size={16} className="absolute left-3 top-2.5 text-slate-500" />
              <input value={f.q} onChange={(e) => set({ q: e.target.value })} aria-label={t("Search claims")} placeholder={t("Search patient, policy number, claim #, procedure...")}
                className="h-9 w-full rounded-lg border border-slate-300 pl-9 pr-8 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100" />
              {f.q && <button onClick={() => set({ q: "" })} className="absolute right-2 top-2.5 text-slate-500 hover:text-slate-600"><X size={15} /></button>}
            </div>
            <select aria-label={t("Status")} value={GROUPS[f.status] ? "" : f.status === "all" ? "" : f.status} onChange={(e) => set({ status: e.target.value || "all" })}
              className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm" title={t("Exact status")}>
              <option value="">{GROUPS[f.status] ? t(GROUPS[f.status].label) : t("Any status")}</option>
              {STATES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
            </select>
            <select aria-label={t("Sort by")} value={f.sort} onChange={(e) => set({ sort: e.target.value })} className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm" title={t("Sort")}>
              {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
            </select>
            <Button variant={more ? "default" : "outline"} onClick={() => setMore(!more)}><SlidersHorizontal size={15} />{t(" Filters")}</Button>
          </div>

          {/* status chips */}
          <div className="flex flex-wrap gap-2">
            {[["all", t("All")], ...Object.entries(GROUPS).map(([k, g]) => [k, t(g.label)])].map(([k, l]) => (
              <button key={k} onClick={() => set({ status: k })}
                className={cn("rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset transition",
                  f.status === k ? "bg-teal-600 text-white ring-teal-600" : "bg-white text-slate-600 ring-slate-300 hover:bg-slate-50")}>
                {l}{k !== "all" && <span className="ml-1.5 opacity-70">{counts[k]}</span>}
              </button>
            ))}
          </div>

          {more && (
            <div className="grid gap-4 rounded-lg bg-slate-50 p-4 md:grid-cols-2">
              <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{t("Date range")}</div>
                <div className="flex flex-wrap items-center gap-2">
                  <select aria-label={t("Date range")} value={f.df} onChange={(e) => set({ df: e.target.value })} className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-sm">
                    {Object.entries(DATE_FIELDS).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
                  </select>
                  <div className="w-44"><DatePicker size="sm" label={t("From date")} placeholder={t("From")} value={f.from} max={f.to || undefined} onChange={(v) => set({ from: v })} /></div>
                  <span className="text-slate-500">{t("to")}</span>
                  <div className="w-44"><DatePicker size="sm" label={t("To date")} placeholder={t("To")} value={f.to} min={f.from || undefined} onChange={(v) => set({ to: v })} /></div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {[["Today", 0], ["Last 7 days", 7], ["Last 30 days", 30], ["Last 90 days", 90]].map(([l, n]) => (
                    <button key={l} onClick={() => set({ from: isoDaysAgo(n), to: isoDaysAgo(0) })} className="rounded-full bg-white px-2.5 py-1 text-xs text-slate-600 ring-1 ring-slate-300 hover:bg-teal-50">{t(l)}</button>
                  ))}
                  <button onClick={() => set({ from: "", to: "" })} className="rounded-full px-2.5 py-1 text-xs text-slate-500 hover:underline">{t("Any time")}</button>
                </div>
                <p className="text-xs text-slate-500">{t("Combine with a status above, e.g. “Rejected” + “Admission date” in October.")}</p>
              </div>
              <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{t("Insurance provider")}</div>
                <select aria-label={t("Insurance provider")} value={f.prov} onChange={(e) => set({ prov: e.target.value })} className="h-9 w-full max-w-xs rounded-lg border border-slate-300 bg-white px-2 text-sm">
                  <option value="">{t("All providers")}</option>
                  {providers.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
                </select>
                <div className="pt-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{t("Claim type")}</div>
                <select aria-label={t("Claim type")} value={f.kind} onChange={(e) => set({ kind: e.target.value })} className="h-9 w-full max-w-xs rounded-lg border border-slate-300 bg-white px-2 text-sm">
                  <option value="">{t("Pre-authorizations and discharge claims")}</option>
                  <option value="preauth">{t("Pre-authorizations only")}</option>
                  <option value="discharge">{t("Discharge claims only")}</option>
                </select>
                <div className="pt-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{t("Billed amount (Rs)")}</div>
                <div className="flex items-center gap-2">
                  <input type="number" min="0" placeholder={t("Min")} value={f.min} onChange={(e) => set({ min: e.target.value })} className="h-9 w-32 rounded-lg border border-slate-300 bg-white px-2 text-sm" />
                  <span className="text-slate-500">{t("to")}</span>
                  <input type="number" min="0" placeholder={t("Max")} value={f.max} onChange={(e) => set({ max: e.target.value })} className="h-9 w-32 rounded-lg border border-slate-300 bg-white px-2 text-sm" />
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
          <span>
            {claims ? <><b className="text-slate-700">{filtered.length}</b>{t(" of {length} claims · billed ", { length: all.length })}<b className="text-slate-700">{rupees(shownBilled)}</b>
              {shownPays > 0 && <>{t(" · insurer pays ")}<b className="text-emerald-700">{rupees(shownPays)}</b></>}</> : t("Loading...")}
          </span>
          <Button variant="ghost" size="sm" onClick={download} disabled={!filtered.length}><Download size={13} />{t(" Export CSV")}</Button>
        </div>

        {/* table */}
        {!claims && !error ? <Skeleton /> : all.length === 0 ? (
          <Empty icon={Inbox} title={t("No claims raised yet")} text={t("Upload a discharge packet to raise your first cashless claim.")}>
            <Link to="/hospital/submit"><Button><FilePlus2 size={16} />{t(" Raise a claim")}</Button></Link>
          </Empty>
        ) : filtered.length === 0 ? (
          <Empty icon={Search} title={t("No claims match these filters")} text={t("Try a different search term or widen the date range.")}>
            <Button variant="outline" onClick={clearAll}>{t("Clear all filters")}</Button>
          </Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="border-y border-slate-100 bg-slate-50/60 text-xs uppercase text-slate-500">
                <tr>
                  <Th onClick={() => set({ sort: "id_desc" })}>{t("Claim")}</Th>
                  <Th onClick={headSort("patient_asc", "patient_desc")} icon={arrow("patient_asc", "patient_desc")}>{t("Patient")}</Th>
                  <Th className="hidden lg:table-cell">{t("Procedure")}</Th>
                  <Th className="hidden md:table-cell" onClick={headSort("admission_desc", "admission_asc")} icon={arrow("admission_desc", "admission_asc")}>{t("Admitted")}</Th>
                  <Th className="hidden md:table-cell text-right" onClick={headSort("billed_desc", "billed_asc")} icon={arrow("billed_desc", "billed_asc")}>{t("Billed")}</Th>
                  <Th>{t("Status")}</Th>
                  <Th className="hidden sm:table-cell" onClick={headSort("updated_desc", "updated_asc")} icon={arrow("updated_desc", "updated_asc")}>{t("Updated")}</Th>
                  <th className="hidden sm:table-cell" />
                </tr>
              </thead>
              <tbody>
                {view.map((c) => (
                  <tr key={c.id} onClick={() => nav(`/hospital/claims/${c.id}`)}
                    className={cn("cursor-pointer border-b border-slate-100 hover:bg-teal-50/40", c.action_required && "bg-orange-50/50")}>
                    <td className={cn("border-l-4 px-2 py-3 font-medium sm:px-4", c.action_required ? "border-orange-400" : "border-transparent")}><Link to={`/hospital/claims/${c.id}`} onClick={(e) => e.stopPropagation()} aria-label={t("Open claim {id}", { id: c.id })} className="text-teal-700 underline-offset-2 hover:underline">#{c.id}</Link>{c.claim_type === "preauth" && <div className="mt-0.5 text-[10px] font-semibold uppercase tracking-wide text-sky-700">{t("Pre-auth")}</div>}</td>
                    <td className="px-2 py-3 sm:px-3"><div className="font-medium">{c.patient || "-"}</div><div className="text-xs text-slate-500">{c.policy_no}{c.provider_short && ` · ${c.provider_short}`}</div></td>
                    <td className="hidden max-w-52 px-3 py-3 xl:max-w-80 text-slate-600 lg:table-cell"><div className="truncate" title={c.procedure}>{c.procedure || "-"}</div></td>
                    <td className="hidden px-3 py-3 text-slate-600 md:table-cell">{niceDate(c.admission_date)}</td>
                    <td className="hidden px-3 py-3 text-right md:table-cell">
                      {c.billed != null ? rupees(c.billed) : "-"}
                      {c.breakdown && <div className="text-xs text-emerald-700">{t("pays {rupees}", { rupees: rupees(c.breakdown.payable) })}</div>}
                    </td>
                    <td className="px-2 py-3 sm:px-3"><StateBadge state={c.state} /><div className="mt-1 hidden max-w-32 truncate text-xs text-slate-500 sm:block sm:max-w-56 xl:max-w-96" title={tx(c.pending_action)}>{tx(c.pending_action)}</div>
                      {c.rejection_headline && <div className="mt-0.5 max-w-56 truncate text-xs font-medium text-red-700 xl:max-w-96" title={c.rejection_headline}>{t("Reason: {rejection_headline}", { rejection_headline: tx(c.rejection_headline) })}</div>}</td>
                    <td className="hidden px-3 py-3 text-xs text-slate-500 sm:table-cell" title={new Date(c.updated_at).toLocaleString()}>{timeAgo(c.updated_at)}</td>
                    <td className="hidden px-3 py-3 text-right sm:table-cell">
                      {c.action_required && <span className="inline-flex items-center gap-1 rounded-lg bg-orange-500 px-2.5 py-1 text-xs font-medium text-white"><Upload size={12} />{t(" Respond")}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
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

const Skeleton = () => (
  <div className="space-y-3 p-4">{[...Array(5)].map((_, i) => <div key={i} className="h-10 animate-pulse rounded-lg bg-slate-100" />)}</div>
);

const Empty = ({ icon: Icon, title, text, children }) => (
  <div className="flex flex-col items-center gap-2 px-6 py-14 text-center">
    <Icon size={34} className="text-slate-300" />
    <h3 className="font-semibold text-slate-700">{title}</h3>
    <p className="max-w-sm text-sm text-slate-500">{text}</p>
    <div className="pt-2">{children}</div>
  </div>
);
