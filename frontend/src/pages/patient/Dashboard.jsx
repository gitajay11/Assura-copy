import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CalendarDays, CheckCircle2, Clock, FileSearch, Hospital, ShieldCheck, XCircle } from "lucide-react";
import { api, patientAuth } from "../../lib/api";
import { cn, rupees } from "../../lib/utils";
import { Badge, Button, Card, CardBody, CardHeader } from "../../components/ui/ui";
import { ErrorBox, Loading, Meter } from "../../components/shared";
import { headline } from "../PatientView";

const BUCKET = {
  active: { label: "Active", tone: "amber", icon: Clock, color: "text-amber-600" },
  completed: { label: "Completed", tone: "green", icon: CheckCircle2, color: "text-emerald-600" },
  rejected: { label: "Rejected", tone: "red", icon: XCircle, color: "text-red-600" },
};
const niceDate = (d) => (d ? new Date(d.length === 10 ? d + "T00:00:00" : d).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "-");

export default function PatientDashboard() {
  const [me, setMe] = useState(null);
  const [claims, setClaims] = useState(null);
  const [tab, setTab] = useState("all");
  const [error, setError] = useState(null);

  useEffect(() => {
    api.patientMe().then(setMe).catch(setError);
    api.patientMyClaims().then(setClaims).catch(setError);
  }, []);

  if (!me || !claims) return error ? <ErrorBox error={error} /> : <Loading />;
  const count = (b) => claims.filter((c) => c.bucket === b).length;
  const paid = claims.filter((c) => c.claim_type !== "preauth").reduce((s, c) => s + (c.payable || 0), 0);   // a pre-auth limit is not money paid
  const shown = tab === "all" ? claims : claims.filter((c) => c.bucket === tab);
  const first = (patientAuth.get()?.name || me.name).split(" ")[0];

  return (
    <div className="space-y-7">
      <div>
        <h1 className="text-2xl font-bold">Hello, {first}</h1>
        <p className="text-sm text-slate-500">Your policies and claims in one place · signed in as {me.email} · mobile {me.mobile}</p>
      </div>
      <ErrorBox error={error} />

      {/* summary tiles double as filters for the claims list below */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {Object.entries(BUCKET).map(([k, b]) => (
          <button key={k} onClick={() => setTab(tab === k ? "all" : k)}
            className={cn("rounded-xl border bg-white p-4 text-left shadow-sm transition hover:shadow-md", tab === k ? "border-teal-500 ring-2 ring-teal-100" : "border-slate-200")}>
            <div className={cn("flex items-center gap-2 text-3xl font-bold", b.color)}>{count(k)}</div>
            <div className="text-xs text-slate-500">{b.label} claims</div>
          </button>
        ))}
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-2xl font-bold text-slate-800">{rupees(paid)}</div>
          <div className="text-xs text-slate-500">Approved for payment by insurers</div>
        </div>
      </div>

      {/* policies */}
      <section className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">My policies</h2>
        <div className="grid gap-4 md:grid-cols-2">
          {me.policies.map((p) => (
            <Card key={p.policy_no}>
              <CardBody className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 font-semibold"><ShieldCheck size={18} className="text-teal-600" /> {p.provider_name}</div>
                    <div className="mt-0.5 text-xs text-slate-500">{p.plan} · {p.policy_no}</div>
                  </div>
                  <Badge tone={p.status === "Active" ? "green" : "red"}>{p.status}</Badge>
                </div>
                <div className="flex items-center gap-2 text-sm text-slate-600"><CalendarDays size={14} /> {niceDate(p.period_start)} to {niceDate(p.period_end)}</div>
                <div>
                  <div className="mb-1 flex justify-between text-xs text-slate-500"><span>Cover used (approved claims)</span><b>{rupees(p.approved_so_far)} of {rupees(p.sum_insured)}</b></div>
                  <Meter value={Math.min(1, p.approved_so_far / p.sum_insured)} invert />
                  <div className="mt-1 text-xs text-slate-400">Remaining cover {rupees(p.remaining)} · {p.claims} claim{p.claims === 1 ? "" : "s"}</div>
                </div>
              </CardBody>
            </Card>
          ))}
        </div>
      </section>

      {/* claims */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">My claims</h2>
          <div className="flex flex-wrap gap-2">
            {[["all", "All", claims.length], ...Object.entries(BUCKET).map(([k, b]) => [k, b.label, count(k)])].map(([k, l, n]) => (
              <button key={k} onClick={() => setTab(k)}
                className={cn("rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset", tab === k ? "bg-teal-600 text-white ring-teal-600" : "bg-white text-slate-600 ring-slate-300 hover:bg-slate-50")}>
                {l} <span className="ml-1 opacity-70">{n}</span>
              </button>
            ))}
          </div>
        </div>

        {shown.length === 0 ? (
          <Card><CardBody className="py-10 text-center text-sm text-slate-500">
            {claims.length === 0 ? "No claims have been raised on your policies yet. When a hospital raises one, it appears here." : `No ${tab} claims.`}
          </CardBody></Card>
        ) : (
          <div className="space-y-3">
            {shown.map((c) => {
              const b = BUCKET[c.bucket];
              return (
                <Card key={c.id}>
                  <CardBody className="space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold">{c.claim_type === "preauth" ? "Pre-authorization" : "Claim"} #{c.id}</span>
                          <Badge tone={b.tone}>{b.label}</Badge>
                          <span className="text-xs text-slate-400">{c.provider_short}</span>
                        </div>
                        <div className="mt-1 text-sm text-slate-700">{c.procedure || c.diagnosis || "Hospital claim"}</div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
                          <span className="inline-flex items-center gap-1"><Hospital size={12} /> {c.hospital}</span>
                          <span className="inline-flex items-center gap-1"><CalendarDays size={12} /> Admitted {niceDate(c.admission_date)}</span>
                          {c.billed != null && <span>Billed {rupees(c.billed)}</span>}
                        </div>
                      </div>
                      <Link to={`/patient/claims/${c.id}`}><Button variant="outline" size="sm"><FileSearch size={14} /> Track claim</Button></Link>
                    </div>

                    <div className="flex gap-1">
                      {c.tracker.stages.map((s) => (
                        <span key={s.label} title={s.label} className={cn("h-1.5 flex-1 rounded-full",
                          s.status === "done" ? "bg-emerald-500" : s.status === "current" ? "bg-teal-500" : s.status === "rejected" ? "bg-red-500" : "bg-slate-200")} />
                      ))}
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                      <div>
                        <div className="font-medium text-slate-800">{headline(c.state, c.claim_type)}</div>
                        <div className="text-xs text-slate-500">{c.pending_action}</div>
                        {c.rejection_headline && <div className="mt-1 text-xs font-medium text-red-700">Reason: {c.rejection_headline}</div>}
                      </div>
                      {c.payable == null && c.estimate && (
                        <div className="text-right text-xs text-sky-800">
                          Estimate: insurer may {c.claim_type === "preauth" ? "authorise" : "pay"} <b>{rupees(c.estimate.payable)}</b> · you may pay <b>{rupees(c.estimate.patient_owes)}</b>
                        </div>
                      )}
                      {c.payable != null && (
                        <div className="text-right text-xs text-slate-500">
                          Insurer pays <b className="text-emerald-700">{rupees(c.payable)}</b> · you pay <b className="text-slate-700">{rupees(c.patient_owes)}</b>
                        </div>
                      )}
                    </div>
                  </CardBody>
                </Card>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
