import { forwardRef, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CalendarDays, CheckCircle2, ChevronRight, Clock, Hospital, Mic, ShieldCheck, XCircle } from "lucide-react";
import { api, patientAuth } from "../../lib/api";
import { cn, rupees } from "../../lib/utils";
import { Badge, Card, CardBody } from "../../components/ui/ui";
import { EmptyState, ErrorBox, Loading } from "../../components/shared";
import VoiceAssistant from "../../components/VoiceAssistant";
import { MoneySplit, headline } from "../PatientView";
import { locale, t, tx } from "../../lib/i18n";

const BUCKET = {
  active: { label: "Active", tone: "amber", icon: Clock, edge: "border-l-amber-400" },
  completed: { label: "Completed", tone: "green", icon: CheckCircle2, edge: "border-l-emerald-500" },
  rejected: { label: "Rejected", tone: "red", icon: XCircle, edge: "border-l-red-500" },
};
export const niceDate = (d) => (d ? new Date(d.length === 10 ? d + "T00:00:00" : d).toLocaleDateString(locale(), { day: "2-digit", month: "short", year: "numeric" }) : "-");
const daysLeft = (end) => (end ? Math.ceil((new Date(end + "T00:00:00") - new Date()) / 86400000) : null);

/** Donut showing how much of the cover is still available. */
export function CoverRing({ remaining, total }) {
  const pct = total > 0 ? Math.max(0, Math.min(1, remaining / total)) : 0;
  const r = 34, c = 2 * Math.PI * r;
  const color = pct > 0.5 ? "#0369a1" : pct > 0.25 ? "#d97706" : "#dc2626";
  return (
    <div className="relative h-24 w-24 shrink-0" role="img" aria-label={t("{v0} percent of your cover is still available", { v0: Math.round(pct * 100) })}>
      <svg viewBox="0 0 80 80" className="h-24 w-24 -rotate-90">
        <circle cx="40" cy="40" r={r} fill="none" stroke="currentColor" strokeWidth="9" className="text-slate-200" />
        <circle cx="40" cy="40" r={r} fill="none" stroke={color} strokeWidth="9" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - pct)} className="transition-[stroke-dashoffset] duration-700" />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="tabular text-lg font-bold leading-none text-slate-900">{Math.round(pct * 100)}%</span>
        <span className="mt-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-600">{t("left")}</span>
      </div>
    </div>
  );
}

export function PolicyCard({ p }) {
  const left = daysLeft(p.period_end);
  return (
    <Card>
      <CardBody className="space-y-4">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2 font-semibold"><ShieldCheck size={18} className="shrink-0 text-teal-600" aria-hidden="true" /> <span className="truncate">{p.provider_name}</span></div>
            <div className="mt-0.5 text-xs text-slate-600">{p.plan} · {p.policy_no}</div>
          </div>
          <Badge tone={p.status === "Active" ? "green" : "red"}>{t(p.status)}</Badge>
        </div>
        <div className="flex items-center gap-4">
          <CoverRing remaining={p.remaining} total={p.sum_insured} />
          <div className="min-w-0 space-y-1">
            <p className="tabular text-2xl font-bold text-slate-900">{rupees(p.remaining)}</p>
            <p className="text-sm text-slate-600">{t("cover remaining of {rupees}", { rupees: rupees(p.sum_insured) })}</p>
            <p className="text-xs text-slate-600">{t("{rupees} used · {claims} claim{s}", { rupees: rupees(p.approved_so_far), claims: p.claims, s: p.claims === 1 ? "" : "s" })}</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-slate-100 pt-3 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1"><CalendarDays size={13} aria-hidden="true" />{t(" {niceDate} to {niceDate3}", { niceDate: niceDate(p.period_start), niceDate3: niceDate(p.period_end) })}</span>
          {left != null && left >= 0 && left <= 90 && <Badge tone="amber">{t("Renews in {left} day{s}", { left, s: left === 1 ? "" : "s" })}</Badge>}
          <Link to={`/patient/policies/${p.policy_no}`} className="ml-auto inline-flex min-h-10 items-center gap-0.5 rounded-lg px-2 text-sm font-semibold text-teal-700 hover:bg-teal-50 focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-sky-600">{t("View policy details ")}<ChevronRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </CardBody>
    </Card>
  );
}

/** Where the claim is, as one plain sentence plus a segmented bar. */
function Progress({ stages }) {
  const cur = stages.findIndex((s) => s.status === "current" || s.status === "rejected");
  const idx = cur >= 0 ? cur : stages.length - 1;
  const rejected = stages.some((s) => s.status === "rejected");
  return (
    <div>
      <div className="flex gap-1" aria-hidden="true">
        {stages.map((s) => (
          <span key={s.label} className={cn("h-1.5 flex-1 rounded-full", s.status === "done" ? "bg-emerald-500" : s.status === "current" ? "bg-teal-500" : s.status === "rejected" ? "bg-red-500" : "bg-slate-200")} />
        ))}
      </div>
      <p className="mt-1.5 text-xs text-slate-600">{t("Step {v1} of {length}: ", { v1: idx + 1, length: stages.length })}<b className="text-slate-800">{rejected ? t("Not approved") : stages[idx].label}</b>
      </p>
    </div>
  );
}

export function ClaimCard({ c }) {
  const b = BUCKET[c.bucket];
  const pre = c.claim_type === "preauth";
  return (
    <article className={cn("group relative rounded-xl border border-l-4 border-slate-200/80 bg-white/85 backdrop-blur-sm shadow-[0_1px_2px_rgba(15,42,67,0.05)] transition duration-150 hover:-translate-y-0.5 hover:shadow-md", b.edge)}>
      <div className="space-y-4 p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">{pre ? t("Pre-authorization") : t("Claim")} #{c.id}</span>
              <Badge tone={b.tone}>{t(b.label)}</Badge>
            </div>
            <h3 className="text-lg font-semibold leading-snug text-slate-900">
              <Link to={`/patient/claims/${c.id}`} className="after:absolute after:inset-0 after:rounded-xl focus-visible:after:outline focus-visible:after:outline-[3px] focus-visible:after:outline-sky-600">
                {headline(c.state, c.claim_type)}
              </Link>
            </h3>
            <p className="text-sm text-slate-600">{tx(c.pending_action)}</p>
            {c.rejection_headline && <p className="text-sm font-medium text-red-700">{t("Reason: {rejection_headline}", { rejection_headline: tx(c.rejection_headline) })}</p>}
          </div>
          <span className="mt-1 hidden shrink-0 items-center gap-0.5 text-sm font-semibold text-teal-700 sm:inline-flex">{t("Track ")}<ChevronRight size={16} className="transition group-hover:translate-x-0.5" aria-hidden="true" /></span>
        </div>

        <Progress stages={c.tracker.stages} />

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
          <span className="font-medium text-slate-800">{c.procedure || c.diagnosis || t("Hospital claim")}</span>
          <span className="inline-flex items-center gap-1"><Hospital size={12} aria-hidden="true" /> {c.hospital}</span>
          <span className="inline-flex items-center gap-1"><CalendarDays size={12} aria-hidden="true" />{t(" Admitted {niceDate}", { niceDate: niceDate(c.admission_date) })}</span>
          <span>{c.provider_short}</span>
        </div>

        {c.payable != null && <MoneySplit pays={c.payable} owes={c.patient_owes} compact />}
        {c.payable == null && c.estimate && (
          <p className="rounded-lg bg-sky-50 px-3 py-2 text-xs text-sky-900">{t("Estimate: the insurer may ")}{pre ? t("authorise") : t("pay")} <b>{rupees(c.estimate.payable)}</b>{t(" · you may pay ")}<b>{rupees(c.estimate.patient_owes)}</b>
          </p>
        )}
      </div>
    </article>
  );
}

/** The claims with their status filter. Used on the dashboard and on the profile page. */
export const ClaimList = forwardRef(function ClaimList({ claims, tab, setTab, className }, ref) {
  const count = (b) => claims.filter((c) => c.bucket === b).length;
  const shown = tab === "all" ? claims : claims.filter((c) => c.bucket === tab);
  return (
    <section ref={ref} className={cn("min-w-0 scroll-mt-24 space-y-4", className)} aria-labelledby="claims-h">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="claims-h" className="text-sm font-semibold uppercase tracking-wide text-slate-600">{t("My claims")}</h2>
        <div className="flex flex-wrap gap-1.5 rounded-2xl border border-white/60 bg-white/50 p-1.5 backdrop-blur-md" role="group" aria-label={t("Filter claims")}>
          {[["all", t("All"), claims.length], ...Object.entries(BUCKET).map(([k, b]) => [k, t(b.label), count(k)])].map(([k, l, n]) => (
            <button key={k} onClick={() => setTab(k)} aria-pressed={tab === k}
              className={cn("min-h-10 rounded-xl px-4 text-sm font-medium transition", tab === k ? "bg-teal-600 text-white shadow-sm" : "text-slate-700 hover:bg-white/70")}>
              {l} <span className={cn("ml-1 rounded-full px-1.5 text-xs tabular", tab === k ? "bg-white/25" : "bg-slate-200/70")}>{n}</span>
            </button>
          ))}
        </div>
      </div>

      {shown.length === 0 ? (
        <Card>
          <EmptyState title={claims.length === 0 ? t("No claims yet") : t("No {tab} claims", { tab: t(BUCKET[tab]?.label || tab).toLowerCase() })}
            text={claims.length === 0 ? t("When a hospital raises a claim on your policy, it will appear here with live status.") : t("Try another filter to see your other claims.")} />
        </Card>
      ) : (
        <div className="space-y-3">{shown.map((c) => <ClaimCard key={c.id} c={c} />)}</div>
      )}
    </section>
  );
});

export default function PatientDashboard() {
  const [me, setMe] = useState(null);
  const [claims, setClaims] = useState(null);
  const [tab, setTab] = useState("all");
  const [error, setError] = useState(null);
  const claimsRef = useRef(null);
  const voiceRef = useRef(null);
  const [voiceShown, setVoiceShown] = useState(false);     // the assistant is on screen: its own mic button is enough
  const ready = !!(me && claims);

  useEffect(() => {
    api.patientMe().then(setMe).catch(setError);
    api.patientMyClaims().then(setClaims).catch(setError);
  }, []);

  useEffect(() => {
    if (!voiceRef.current) return;
    const seen = new IntersectionObserver(([e]) => setVoiceShown(e.isIntersecting), { rootMargin: "-20% 0px -20% 0px" });
    seen.observe(voiceRef.current);
    return () => seen.disconnect();
  }, [ready]);

  if (!me || !claims) return error ? <ErrorBox error={error} retry /> : <Loading />;
  const count = (b) => claims.filter((c) => c.bucket === b).length;
  const paid = claims.filter((c) => c.claim_type !== "preauth").reduce((s, c) => s + (c.payable || 0), 0);   // a pre-auth limit is not money paid
  const first = (patientAuth.get()?.name || me.name).split(" ")[0];
  const active = count("active");
  const summary = active > 0
    ? t("You have {active} active claim{s}. This page updates by itself, so you don't need to chase anyone.", { active, s: active === 1 ? "" : "s" })
    : claims.length ? t("None of your claims need anything from you right now.") : t("No claims have been raised on your policies yet.");
  // a tile in the hero opens the matching list below it
  const open = (k) => { setTab(k); claimsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }); };
  const tiles = [["active", active], ["completed", count("completed")], ["rejected", count("rejected")]];

  return (
    <div className="space-y-6">
      <section className="fade-up relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#0c4a6e] via-[#075985] to-[#0369a1] p-6 text-white shadow-xl shadow-sky-900/15 sm:p-8 lg:p-10">
        <div aria-hidden="true" className="pointer-events-none absolute -right-10 -top-10 h-56 w-56 rounded-full bg-white/10" />
        <div aria-hidden="true" className="pointer-events-none absolute -bottom-20 right-40 h-48 w-48 rounded-full bg-white/5" />
        <div className="relative grid gap-6 lg:grid-cols-[1.1fr_1fr] lg:items-center lg:gap-10">
          <div>
            <p className="text-sm font-medium text-[#e0f2fe]">{t("Welcome back")}</p>
            <h1 className="mt-0.5 text-3xl font-bold sm:text-4xl lg:text-5xl">{t("Hello, {first}", { first })}</h1>
            <p className="mt-3 max-w-xl text-[#f0f9ff]">{summary}</p>
            <p className="mt-5 text-xs text-[#e0f2fe]">{t("Signed in as {email} · mobile {mobile}", { email: me.email, mobile: me.mobile })}</p>
            {me.policies.length > 0
              ? <Link to="/patient/profile" className="mt-3 inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-white/15 px-4 text-sm font-semibold ring-1 ring-inset ring-white/30 backdrop-blur-md hover:bg-white/25 focus-visible:outline-white"><ShieldCheck size={16} aria-hidden="true" />{t("My policies")} ({me.policies.length})<ChevronRight size={16} aria-hidden="true" /></Link>
              : <Link to="/patient/buy" className="mt-3 inline-flex min-h-10 items-center rounded-xl bg-white px-4 text-sm font-semibold text-[#075985]">{t("Buy a policy")}</Link>}
          </div>
          <dl className="grid grid-cols-2 gap-3">
            {tiles.map(([k, n]) => {
              const b = BUCKET[k], Icon = b.icon, on = tab === k;
              return (
                <button key={k} type="button" onClick={() => open(k)} aria-pressed={on} aria-controls="claims-h"
                  className={cn("group rounded-2xl p-4 text-left ring-1 ring-inset backdrop-blur-md transition duration-150 hover:-translate-y-0.5 hover:bg-white/20 focus-visible:outline-white",
                    on ? "bg-white/25 ring-white/60" : "bg-white/10 ring-white/15")}>
                  <div className="flex items-center justify-between">
                    <dt className="text-xs font-medium text-[#e0f2fe]">{k === "active" ? t("Active claims") : t(b.label)}</dt>
                    <Icon size={16} className="text-[#e0f2fe] opacity-80" aria-hidden="true" />
                  </div>
                  <dd className="tabular mt-1 text-3xl font-bold leading-none">{n}</dd>
                </button>
              );
            })}
            <div className="rounded-2xl bg-white/10 p-4 ring-1 ring-inset ring-white/15 backdrop-blur-md">
              <dt className="text-xs font-medium text-[#e0f2fe]">{t("Approved for payment")}</dt>
              <dd className="tabular mt-1 text-2xl font-bold leading-tight">{rupees(paid)}</dd>
            </div>
          </dl>
        </div>
      </section>
      <ErrorBox error={error} />

      <div className="grid items-start gap-6 lg:grid-cols-12">
        <ClaimList ref={claimsRef} claims={claims} tab={tab} setTab={setTab} className="lg:col-span-7 xl:col-span-8" />

        <aside id="voice-card" ref={voiceRef} className="scroll-mt-24 lg:sticky lg:top-24 lg:col-span-5 xl:col-span-4">
          <VoiceAssistant claims={claims} policies={me.policies} />
        </aside>
      </div>

      {/* phones: the assistant sits below the claims, so a mic button stays within reach */}
      <button type="button" aria-label={t("Tap and speak")} onClick={() => { document.getElementById("voice-card")?.scrollIntoView({ behavior: "smooth" }); document.getElementById("voice-mic")?.click(); }}
        className={cn("fixed bottom-24 right-4 z-20 flex h-14 w-14 items-center justify-center rounded-full bg-teal-600 text-white shadow-lg shadow-sky-900/30 transition sm:bottom-6 lg:hidden", voiceShown && "invisible opacity-0")}>
        <Mic size={24} aria-hidden="true" />
      </button>
    </div>
  );
}
