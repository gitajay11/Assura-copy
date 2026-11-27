import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertCircle, ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Download, FilePlus2, Inbox,
  Search, SlidersHorizontal, Upload, X,
} from "lucide-react";
import { api, auth } from "../../lib/api";
import { cn, kindLabel, label, rupees, timeAgo } from "../../lib/utils";
import { Button, Card } from "../../components/ui/ui";
import { ErrorBox, StateBadge } from "../../components/shared";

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
const niceDate = (d) => (d ? new Date(d.length === 10 ? d + "T00:00:00" : d).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "-");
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
  const insurerPays = all.reduce((s, c) => s + (c.breakdown?.payable || 0), 0);
  const shownBilled = filtered.reduce((s, c) => s + (c.billed || 0), 0);
  const shownPays = filtered.reduce((s, c) => s + (c.breakdown?.payable || 0), 0);

  const active = [];
  if (f.q) active.push(["q", `Search: “${f.q}”`]);
  if (f.status !== "all") active.push(["status", `Status: ${GROUPS[f.status]?.label || label(f.status)}`]);
  if (f.from || f.to) active.push(["date", `${DATE_FIELDS[f.df]}: ${f.from ? niceDate(f.from) : "any"} → ${f.to ? niceDate(f.to) : "any"}`]);
  if (f.min !== "" || f.max !== "") active.push(["amount", `Billed: ${f.min !== "" ? rupees(+f.min) : "any"} – ${f.max !== "" ? rupees(+f.max) : "any"}`]);
  const providers = [...new Map(all.filter((c) => c.provider).map((c) => [c.provider, c.provider_short])).entries()];
  if (f.kind) active.push(["kind", `Type: ${kindLabel(f.kind)}`]);
  if (f.prov) active.push(["prov", `Provider: ${providers.find(([id]) => id === f.prov)?.[1] || f.prov}`]);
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
          <h1 className="text-2xl font-bold">Claims dashboard</h1>
          <p className="text-sm text-slate-500">{auth.get()?.hospital}</p>
        </div>
        <Link to="/hospital/submit"><Button><FilePlus2 size={16} /> Raise new claim</Button></Link>
      </div>
      <ErrorBox error={error} />

      {/* summary tiles double as quick filters */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Tile active={f.status === "all"} onClick={() => set({ status: "all" })} value={all.length} label="All claims" sub={claims ? `${rupees(all.reduce((s, c) => s + (c.billed || 0), 0))} billed` : ""} />
        {Object.entries(GROUPS).map(([k, g]) => (
          <Tile key={k} active={f.status === k} tone={g.tone} onClick={() => set({ status: f.status === k ? "all" : k })}
            value={counts[k]} label={g.label} sub={k === "approved" && counts[k] ? `${rupees(insurerPays)} payable` : ""} pulse={k === "action" && counts[k] > 0} />
        ))}
      </div>

      {todo.length > 0 && f.status !== "action" && (
        <button onClick={() => set({ status: "action" })} className="flex w-full items-center gap-3 rounded-xl border border-orange-300 bg-orange-50 px-4 py-3 text-left text-sm text-orange-900 hover:bg-orange-100">
          <AlertCircle size={18} className="shrink-0" />
          <span><b>{todo.length} claim{todo.length > 1 ? "s" : ""} waiting on you.</b> {todo.slice(0, 2).map((c) => `#${c.id} ${c.pending_action}`).join(" · ")}</span>
          <span className="ml-auto shrink-0 font-medium">Show →</span>
        </button>
      )}

      <Card>
        {/* filter bar */}
        <div className="space-y-3 border-b border-slate-100 p-4">
          <div className="flex flex-wrap gap-3">
            <div className="relative min-w-60 flex-1">
              <Search size={16} className="absolute left-3 top-2.5 text-slate-400" />
              <input value={f.q} onChange={(e) => set({ q: e.target.value })} placeholder="Search patient, policy number, claim #, procedure..."
                className="h-9 w-full rounded-lg border border-slate-300 pl-9 pr-8 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100" />
              {f.q && <button onClick={() => set({ q: "" })} className="absolute right-2 top-2.5 text-slate-400 hover:text-slate-600"><X size={15} /></button>}
            </div>
            <select value={GROUPS[f.status] ? "" : f.status === "all" ? "" : f.status} onChange={(e) => set({ status: e.target.value || "all" })}
              className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm" title="Exact status">
              <option value="">{GROUPS[f.status] ? GROUPS[f.status].label : "Any status"}</option>
              {STATES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
            </select>
            <select value={f.sort} onChange={(e) => set({ sort: e.target.value })} className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm" title="Sort">
              {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <Button variant={more ? "default" : "outline"} onClick={() => setMore(!more)}><SlidersHorizontal size={15} /> Filters</Button>
          </div>

          {/* status chips */}
          <div className="flex flex-wrap gap-2">
            {[["all", "All"], ...Object.entries(GROUPS).map(([k, g]) => [k, g.label])].map(([k, l]) => (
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
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Date range</div>
                <div className="flex flex-wrap items-center gap-2">
                  <select value={f.df} onChange={(e) => set({ df: e.target.value })} className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-sm">
                    {Object.entries(DATE_FIELDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                  <input type="date" value={f.from} max={f.to || undefined} onChange={(e) => set({ from: e.target.value })} className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-sm" />
                  <span className="text-slate-400">to</span>
                  <input type="date" value={f.to} min={f.from || undefined} onChange={(e) => set({ to: e.target.value })} className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-sm" />
                </div>
                <div className="flex flex-wrap gap-2">
                  {[["Today", 0], ["Last 7 days", 7], ["Last 30 days", 30], ["Last 90 days", 90]].map(([l, n]) => (
                    <button key={l} onClick={() => set({ from: isoDaysAgo(n), to: isoDaysAgo(0) })} className="rounded-full bg-white px-2.5 py-1 text-xs text-slate-600 ring-1 ring-slate-300 hover:bg-teal-50">{l}</button>
                  ))}
                  <button onClick={() => set({ from: "", to: "" })} className="rounded-full px-2.5 py-1 text-xs text-slate-500 hover:underline">Any time</button>
                </div>
                <p className="text-xs text-slate-400">Combine with a status above, e.g. “Rejected” + “Admission date” in October.</p>
              </div>
              <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Insurance provider</div>
                <select value={f.prov} onChange={(e) => set({ prov: e.target.value })} className="h-9 w-full max-w-xs rounded-lg border border-slate-300 bg-white px-2 text-sm">
                  <option value="">All providers</option>
                  {providers.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
                </select>
                <div className="pt-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Claim type</div>
                <select value={f.kind} onChange={(e) => set({ kind: e.target.value })} className="h-9 w-full max-w-xs rounded-lg border border-slate-300 bg-white px-2 text-sm">
                  <option value="">Pre-authorizations and discharge claims</option>
                  <option value="preauth">Pre-authorizations only</option>
                  <option value="discharge">Discharge claims only</option>
                </select>
                <div className="pt-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Billed amount (Rs)</div>
                <div className="flex items-center gap-2">
                  <input type="number" min="0" placeholder="Min" value={f.min} onChange={(e) => set({ min: e.target.value })} className="h-9 w-32 rounded-lg border border-slate-300 bg-white px-2 text-sm" />
                  <span className="text-slate-400">to</span>
                  <input type="number" min="0" placeholder="Max" value={f.max} onChange={(e) => set({ max: e.target.value })} className="h-9 w-32 rounded-lg border border-slate-300 bg-white px-2 text-sm" />
                </div>
              </div>
            </div>
          )}

          {active.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-slate-400">Filters:</span>
              {active.map(([k, l]) => (
                <span key={k} className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2.5 py-1 text-teal-800 ring-1 ring-teal-200">
                  {l}<button onClick={() => dropChip(k)} className="hover:text-red-600"><X size={12} /></button>
                </span>
              ))}
              <button onClick={clearAll} className="text-slate-500 underline hover:text-slate-800">Clear all</button>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-xs text-slate-500">
          <span>
            {claims ? <><b className="text-slate-700">{filtered.length}</b> of {all.length} claims · billed <b className="text-slate-700">{rupees(shownBilled)}</b>
              {shownPays > 0 && <> · insurer pays <b className="text-emerald-700">{rupees(shownPays)}</b></>}</> : "Loading..."}
          </span>
          <Button variant="ghost" size="sm" onClick={download} disabled={!filtered.length}><Download size={13} /> Export CSV</Button>
        </div>

        {/* table */}
        {!claims && !error ? <Skeleton /> : all.length === 0 ? (
          <Empty icon={Inbox} title="No claims raised yet" text="Upload a discharge packet to raise your first cashless claim.">
            <Link to="/hospital/submit"><Button><FilePlus2 size={16} /> Raise a claim</Button></Link>
          </Empty>
        ) : filtered.length === 0 ? (
          <Empty icon={Search} title="No claims match these filters" text="Try a different search term or widen the date range.">
            <Button variant="outline" onClick={clearAll}>Clear all filters</Button>
          </Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-y border-slate-100 bg-slate-50/60 text-xs uppercase text-slate-400">
                <tr>
                  <Th onClick={() => set({ sort: "id_desc" })}>Claim</Th>
                  <Th onClick={headSort("patient_asc", "patient_desc")} icon={arrow("patient_asc", "patient_desc")}>Patient</Th>
                  <Th className="hidden lg:table-cell">Procedure</Th>
                  <Th className="hidden md:table-cell" onClick={headSort("admission_desc", "admission_asc")} icon={arrow("admission_desc", "admission_asc")}>Admitted</Th>
                  <Th className="hidden md:table-cell text-right" onClick={headSort("billed_desc", "billed_asc")} icon={arrow("billed_desc", "billed_asc")}>Billed</Th>
                  <Th>Status</Th>
                  <Th className="hidden sm:table-cell" onClick={headSort("updated_desc", "updated_asc")} icon={arrow("updated_desc", "updated_asc")}>Updated</Th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {view.map((c) => (
                  <tr key={c.id} onClick={() => nav(`/hospital/claims/${c.id}`)}
                    className={cn("cursor-pointer border-b border-slate-100 hover:bg-teal-50/40", c.action_required && "bg-orange-50/50")}>
                    <td className={cn("border-l-4 px-4 py-3 font-medium", c.action_required ? "border-orange-400" : "border-transparent")}>#{c.id}{c.claim_type === "preauth" && <div className="mt-0.5 text-[10px] font-semibold uppercase tracking-wide text-sky-700">Pre-auth</div>}</td>
                    <td className="px-3 py-3"><div className="font-medium">{c.patient || "-"}</div><div className="text-xs text-slate-400">{c.policy_no}{c.provider_short && ` · ${c.provider_short}`}</div></td>
                    <td className="hidden max-w-52 px-3 py-3 text-slate-600 lg:table-cell"><div className="truncate" title={c.procedure}>{c.procedure || "-"}</div></td>
                    <td className="hidden px-3 py-3 text-slate-600 md:table-cell">{niceDate(c.admission_date)}</td>
                    <td className="hidden px-3 py-3 text-right md:table-cell">
                      {c.billed != null ? rupees(c.billed) : "-"}
                      {c.breakdown && <div className="text-xs text-emerald-700">pays {rupees(c.breakdown.payable)}</div>}
                    </td>
                    <td className="px-3 py-3"><StateBadge state={c.state} /><div className="mt-1 max-w-56 truncate text-xs text-slate-500" title={c.pending_action}>{c.pending_action}</div>
                      {c.rejection_headline && <div className="mt-0.5 max-w-56 truncate text-xs font-medium text-red-700" title={c.rejection_headline}>Reason: {c.rejection_headline}</div>}</td>
                    <td className="hidden px-3 py-3 text-xs text-slate-400 sm:table-cell" title={new Date(c.updated_at).toLocaleString()}>{timeAgo(c.updated_at)}</td>
                    <td className="px-3 py-3 text-right">
                      {c.action_required && <span className="inline-flex items-center gap-1 rounded-lg bg-orange-500 px-2.5 py-1 text-xs font-medium text-white"><Upload size={12} /> Respond</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {filtered.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs text-slate-500">
            <label className="flex items-center gap-2">Rows
              <select value={pageSize} onChange={(e) => setPageSize(+e.target.value)} className="h-8 rounded-lg border border-slate-300 bg-white px-2">
                {[10, 25, 50].map((n) => <option key={n}>{n}</option>)}
              </select>
            </label>
            <div className="flex items-center gap-2">
              <span>Page {Math.min(page, pages)} of {pages}</span>
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft size={14} /></Button>
              <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)}><ChevronRight size={14} /></Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}

function Tile({ value, label: l, sub, active, onClick, tone = "slate", pulse }) {
  const color = { slate: "text-slate-800", orange: "text-orange-600", amber: "text-amber-600", green: "text-emerald-600", red: "text-red-600" }[tone];
  return (
    <button onClick={onClick} className={cn("rounded-xl border bg-white p-4 text-left shadow-sm transition hover:shadow-md",
      active ? "border-teal-500 ring-2 ring-teal-100" : "border-slate-200")}>
      <div className={cn("flex items-center gap-2 text-3xl font-bold", color)}>{value}{pulse && <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-orange-500" />}</div>
      <div className="text-xs text-slate-500">{l}</div>
      <div className="mt-0.5 h-4 truncate text-xs text-slate-400">{sub}</div>
    </button>
  );
}

const Th = ({ children, onClick, icon, className }) => (
  <th className={cn("px-3 py-2 font-medium first:px-4", className)}>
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
