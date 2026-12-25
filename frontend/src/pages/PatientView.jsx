import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertCircle, CheckCircle2, Clock, Eye, FileText, Hourglass, ListChecks, ShieldCheck, XCircle } from "lucide-react";
import DocumentViewer from "../components/DocumentViewer";
import { api } from "../lib/api";
import { cn, label, niceDate, rupees } from "../lib/utils";
import { Button, Card, CardBody, CardHeader } from "../components/ui/ui";
import { ErrorBox, Loading, Timeline } from "../components/shared";
import AppealCard from "../components/AppealCard";
import RejectionCard from "../components/RejectionCard";
import ThemeToggle from "../components/ThemeToggle";
import { BackLink, GlassBackdrop, GlassHeader } from "../components/GlassNav";
import { locale, t, tx } from "../lib/i18n";

// Plain-language status for the patient. No jargon, no internal scores.
export const PRE_HEADLINE = {
  APPROVED: "Good news: your pre-authorization is approved",
  REJECTED: "Your pre-authorization could not be approved",
  REVIEWER_QUEUE: "An insurance reviewer will look at your pre-authorization next",
  AI_REVIEW: "Your pre-authorization is being reviewed",
};
const APPEAL_HEADLINE = {
  open: { REVIEWER_QUEUE: "Your appeal is with a new reviewer" },
  approved: { APPROVED: "Good news: your appeal was accepted" },
  rejected: { REJECTED: "Your appeal was not accepted" },
};
export const headline = (state, kind, lang, appeal) => t(APPEAL_HEADLINE[appeal]?.[state] || (kind === "preauth" && PRE_HEADLINE[state]) || HEADLINE[state], undefined, lang);

export const HEADLINE = {
  SUBMITTED: "We have received your claim",
  DOCS_CHECK: "We are checking your documents",
  INCOMPLETE: "We need a few more documents from the hospital",
  AWAITING_HOSPITAL: "We are waiting for the hospital to reply",
  AI_REVIEW: "Your claim is being reviewed",
  REVIEWER_QUEUE: "An insurance reviewer will look at your claim next",
  QUERY_RAISED: "We have asked the hospital a question",
  APPROVED: "Good news: your claim is approved",
  SETTLEMENT: "Your claim is settled",
  REJECTED: "Your claim could not be approved",
};

/** How the status banner looks: good news, bad news, waiting on the hospital, or simply in progress. */
const LOOK = {
  good: { box: "border-emerald-200 bg-gradient-to-br from-emerald-50 to-white", icon: "bg-emerald-600 text-white", Icon: CheckCircle2, chip: "bg-emerald-100 text-emerald-900" },
  bad: { box: "border-red-200 bg-gradient-to-br from-red-50 to-white", icon: "bg-red-600 text-white", Icon: XCircle, chip: "bg-red-100 text-red-900" },
  hospital: { box: "border-amber-200 bg-gradient-to-br from-amber-50 to-white", icon: "bg-amber-500 text-[#1c1917]", Icon: AlertCircle, chip: "bg-amber-100 text-amber-900" },
  wait: { box: "border-sky-200 bg-gradient-to-br from-sky-50 to-white", icon: "bg-teal-600 text-white", Icon: Hourglass, chip: "bg-sky-100 text-sky-900" },
};
const lookFor = (state) =>
  ["APPROVED", "SETTLEMENT"].includes(state) ? LOOK.good : state === "REJECTED" ? LOOK.bad
    : ["INCOMPLETE", "AWAITING_HOSPITAL", "QUERY_RAISED"].includes(state) ? LOOK.hospital : LOOK.wait;

/** What the patient should expect or do next, in plain words. */
const nextSteps = (d, bd) => {
  const pre = d.claim_type === "preauth";
  if (["INCOMPLETE", "AWAITING_HOSPITAL", "QUERY_RAISED"].includes(d.state))
    return [t("Nothing for you to do. We have asked your hospital to reply."), t("If this takes long, call the hospital's insurance desk and mention the claim number.")];
  if (["SUBMITTED", "DOCS_CHECK", "AI_REVIEW", "REVIEWER_QUEUE"].includes(d.state))
    return [t("Nothing for you to do right now."), ...(d.state === "REVIEWER_QUEUE" && !d.appeal?.status ? [pre ? t("Insurance rules (IRDAI) give the insurer 1 hour to answer a pre-authorization.") : t("Insurance rules (IRDAI) give the insurer 3 hours to answer a discharge request.")] : []), t("This page refreshes by itself. A person at the insurance company makes the final decision.")];
  if (d.state === "APPROVED")
    return pre
      ? [t("Your hospital can treat you without upfront payment, up to the approved limit."), bd ? t("Charges above that limit, about {amt}, are paid by you to the hospital.", { amt: rupees(bd.patient_owes) }) : t("Anything above the limit is paid by you to the hospital.")]
      : [t("The insurer will pay its share to the hospital directly."), bd ? t("You pay {amt} to the hospital's billing desk.", { amt: rupees(bd.patient_owes) }) : t("You pay your share to the hospital's billing desk.")];
  if (d.state === "SETTLEMENT")
    return [t("The insurer's payment has been released to the hospital."), bd ? t("If you have not already, pay your share of {amt} at the hospital's billing desk.", { amt: rupees(bd.patient_owes) }) : t("If you have not already, pay your share at the hospital's billing desk.")];
  return null;   // a rejected claim gets the dedicated "why" card instead
};

const kb = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const when = (iso) => new Date(iso).toLocaleDateString(locale(), { day: "2-digit", month: "short", year: "numeric" });

/** One bar showing how a bill is shared: the insurer's part and the patient's part. */
export function MoneySplit({ pays, owes, compact = false, paysLabel = "Insurer pays", owesLabel = "You pay" }) {
  const total = (pays || 0) + (owes || 0);
  const pct = total > 0 ? Math.round(((pays || 0) / total) * 100) : 0;
  return (
    <div>
      <div className="flex h-2.5 overflow-hidden rounded-full bg-slate-200" role="img" aria-label={t("{paysLabel} {pct} percent, {owesLabel} {v3} percent", { paysLabel: t(paysLabel), pct, owesLabel: t(owesLabel), v3: 100 - pct })}>
        <div className="bg-emerald-500 transition-[width] duration-500" style={{ width: `${pct}%` }} />
        <div className="bg-slate-400" style={{ width: `${100 - pct}%` }} />
      </div>
      <dl className={cn("mt-2 flex justify-between gap-4", compact ? "text-xs" : "text-sm")}>
        <div><dt className="inline text-slate-600"><span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-emerald-500" aria-hidden="true" />{t(paysLabel)} </dt><dd className="tabular inline font-semibold text-emerald-800">{rupees(pays)}</dd></div>
        <div className="text-right"><dt className="inline text-slate-600"><span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-slate-400" aria-hidden="true" />{t(owesLabel)} </dt><dd className="tabular inline font-semibold text-slate-800">{rupees(owes)}</dd></div>
      </dl>
    </div>
  );
}

/** What the AI's own calculation says the claim will probably pay, before the reviewer has decided. */
function Estimate({ est, pre }) {
  return (
    <Card className="border-sky-200">
      <CardHeader title={pre ? t("Expected cashless limit (estimate)") : t("What this might mean for you (estimate)")} className="bg-sky-50/60" />
      <CardBody className="space-y-4 text-sm">
        <MoneySplit pays={est.payable} owes={est.patient_owes} />
        <p className="text-slate-700">
          {pre ? t("The insurer may authorise up to ") : t("The insurer may pay about ")}<b className="text-emerald-800">{rupees(est.payable)}</b>
          {pre ? t(". The hospital would collect the rest from you.") : t(" to the hospital. You may pay about ")}{!pre && <b>{rupees(est.patient_owes)}</b>}{!pre && "."}
        </p>
        {est.disallowed.length > 0 && <Uncovered items={est.disallowed} title={t("Charges that may not be covered")} />}
        <p className="rounded-lg bg-sky-50 px-3 py-2 text-xs text-sky-900">{t("This is an estimate, not a decision. The amounts become final only when the insurer's reviewer approves the ")}{pre ? t("pre-authorization") : t("claim")}.</p>
      </CardBody>
    </Card>
  );
}

/** Charges the policy does not cover, one plain card each, with the policy clause available on demand. */
function Uncovered({ items, title = "Why some charges are not covered" }) {
  return (
    <div className="space-y-2">
      <p className="text-sm font-semibold text-slate-800">{t(title)}</p>
      <ul className="space-y-2">
        {items.map((x, i) => (
          <li key={i} className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3">
            <div className="min-w-0">
              <p className="text-sm font-medium text-slate-900">{x.item}</p>
              <p className="text-xs text-slate-600">{t("{label} · policy clause {clause_id}", { label: label(x.reason), clause_id: x.clause_id })}</p>
            </div>
            <span className="tabular shrink-0 text-sm font-semibold text-slate-800">{rupees(x.amount)}</span>
          </li>
        ))}
      </ul>
      <p className="text-xs text-slate-600">{t("These amounts are paid by you to the hospital. If you think a charge should be covered, ask the hospital's insurance desk to raise it with the insurer.")}</p>
    </div>
  );
}

/** Every document the hospital submitted for this claim, openable by the patient (their own claim only). */
function Documents({ claimId, docs, provider }) {
  const [viewing, setViewing] = useState(null);
  return (
    <Card>
      <CardHeader title={t("Documents submitted ({length})", { length: docs.length })} />
      <CardBody className="space-y-3">
        <p className="text-sm text-slate-600">{t("These are the documents your hospital sent")}{provider ? t(" to {provider}", { provider }) : ""}{t(" for this claim.")}</p>
        {docs.length === 0 ? (
          <p className="text-sm text-slate-600">{t("No documents have been received yet.")}</p>
        ) : (
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
            {docs.map((x) => (
              <li key={x.name} className="flex items-center gap-3 px-3 py-2.5">
                <FileText size={18} className="shrink-0 text-teal-600" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium">{DOC_LABEL[x.type] ? t(DOC_LABEL[x.type]) : label(x.type)}</div>
                  <div className="truncate text-xs text-slate-600">{t("{name} · {kb} · received {when}", { name: x.name, kb: kb(x.size), when: when(x.uploaded_at) })}</div>
                </div>
                <Button variant="outline" size="sm" onClick={() => setViewing(x)} aria-label={t("View {v0}", { v0: DOC_LABEL[x.type] ? t(DOC_LABEL[x.type]) : label(x.type) })}><Eye size={14} aria-hidden="true" />{t(" View")}</Button>
              </li>
            ))}
          </ul>
        )}
        {viewing && <DocumentViewer title={DOC_LABEL[viewing.type] ? t(DOC_LABEL[viewing.type]) : label(viewing.type)} fileName={viewing.name} load={() => api.patientDocumentBlob(claimId, viewing.name)} onClose={() => setViewing(null)} />}
      </CardBody>
    </Card>
  );
}

const DOC_LABEL = { bill: "Hospital bill", discharge_summary: "Discharge summary", preauth_form: "Pre-authorisation form", id_proof: "Patient ID proof", other: "Other document" };

/**
 * Claim status for a patient.
 * - public (default): /track/:id, reached from the policy-number + date-of-birth lookup.
 * - portal: /patient/claims/:id, for a signed-in patient (their own claims only); lives inside the patient layout.
 */
export default function PatientView({ portal = false }) {
  const { id } = useParams();
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    const fetchClaim = portal ? api.patientMyClaim : api.patientClaim;
    const load = () => fetchClaim(id).then(setD).catch(setError);
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [id, portal]);

  if (!d) return error ? <div className="p-6"><ErrorBox error={error} retry /></div> : <Loading />;
  const bd = d.breakdown;
  const decided = ["APPROVED", "SETTLEMENT"].includes(d.state);   // the API only sends amounts once decided
  const owner = { Hospital: "the hospital", Reviewer: "an insurance reviewer", "TPA-AI": "Assura", Insurer: "the insurer", Patient: "you" }[d.owner] || d.owner;
  const look = lookFor(d.state);
  const steps = nextSteps(d, decided ? bd : null);
  const pre = d.claim_type === "preauth";

  const content = (
    <div className="space-y-4">
      <section aria-live="polite" className={cn("fade-up rounded-2xl border p-5 sm:p-6", look.box)}>
        <div className="flex items-start gap-4">
          <span className={cn("flex h-12 w-12 shrink-0 items-center justify-center rounded-full", look.icon)}><look.Icon size={26} aria-hidden="true" /></span>
          <div className="min-w-0 space-y-2">
            <p className="text-sm text-slate-600">
              {pre ? t("Pre-authorization") : t("Claim")} #{d.id} · {d.patient} · {d.hospital}
              {portal && d.provider_short && <> · {d.provider_short}</>}
            </p>
            <h1 className="text-balance text-2xl font-bold leading-tight text-slate-900 sm:text-3xl">{headline(d.state, d.claim_type, undefined, d.appeal?.status)}</h1>
            <p className="text-slate-700">{t("Right now: {v1}.", { v1: tx(d.pending_action).toLowerCase() })}</p>
            <p className={cn("inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium", look.chip)}><Clock size={14} aria-hidden="true" /> {d.state === "REJECTED" ? t("Decision made") : d.state === "SETTLEMENT" || (d.state === "APPROVED" && d.claim_type === "preauth") ? t("Completed") : t("Waiting on {owner}", { owner: t(owner) })}</p>
            {portal && (d.procedure || d.admission_date) && (
              <p className="text-sm text-slate-600">{[d.procedure, d.admission_date && t("Admitted {niceDate}", { niceDate: niceDate(d.admission_date) }), d.billed != null && t("Billed {amount}", { amount: rupees(d.billed) })].filter(Boolean).join(" · ")}</p>
            )}
            {d.tracker.delay_reason && <p role="status" className="rounded-lg bg-amber-100 px-3 py-2 text-sm text-amber-950">{t("This is taking longer than usual. {delay_reason}.", { delay_reason: tx(d.tracker.delay_reason) })}</p>}
          </div>
        </div>
      </section>

      {/* on a wide screen the detail cards sit in two columns under the status banner */}
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
      <Card><CardHeader title={t("Where your claim is")} /><CardBody><Timeline stages={d.tracker.stages} owner={owner} /></CardBody></Card>

      {steps && (
        <Card>
          <CardHeader title={t("What happens next")} right={<ListChecks size={18} className="text-teal-600" aria-hidden="true" />} />
          <CardBody>
            <ul className="space-y-2 text-sm text-slate-700">
              {steps.map((s, i) => (
                <li key={i} className="flex gap-2.5"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-teal-600" aria-hidden="true" />{s}</li>
              ))}
            </ul>
          </CardBody>
        </Card>
      )}

      {portal && d.estimate && !decided && <Estimate est={d.estimate} pre={pre} />}
      {decided && bd && (
        <Card>
          <CardHeader title={t("What this means for you")} />
          <CardBody className="space-y-4">
            <MoneySplit pays={bd.payable} owes={bd.patient_owes} />
            {bd.disallowed.length > 0 && <Uncovered items={bd.disallowed} />}
          </CardBody>
        </Card>
      )}
      {portal && d.rejection && <RejectionCard rej={d.rejection} provider={d.provider_name} canAppeal={!!(d.appeal?.can_appeal || d.appeal?.status)} />}
      {portal && d.appeal && <AppealCard claim={d} onDone={setD} />}
      {!portal && d.state === "REJECTED" && <p className="px-1 text-sm text-slate-700">{t("If you think this is wrong, you can appeal.")} <Link to={`/patient/claims/${d.id}`} className="font-semibold text-teal-700 underline-offset-2 hover:underline">{t("Sign in to the patient portal")}</Link></p>}
      {portal && <Documents claimId={d.id} docs={d.documents || []} provider={d.provider_short} />}
      </div>
    </div>
  );

  if (portal) {
    return (
      <div className="space-y-4">
        <BackLink to="/patient">{t(" My dashboard")}</BackLink>
        {content}
      </div>
    );
  }
  return (
    <div className="relative min-h-screen overflow-x-clip">
      <GlassBackdrop />
      <GlassHeader>
        <Link to="/track" className="flex items-center gap-2 text-lg font-bold text-teal-700"><ShieldCheck aria-hidden="true" />{t(" Assura · Claim status")}</Link>
        <ThemeToggle />
      </GlassHeader>
      <div className="mx-auto max-w-[1440px] space-y-4 px-4 pb-10 pt-28 sm:px-6 lg:px-8">
        <BackLink to="/track">{t("Track my claim")}</BackLink>
        {content}
      </div>
    </div>
  );
}
