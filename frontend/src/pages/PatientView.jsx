import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Clock, Eye, FileText, ShieldCheck } from "lucide-react";
import { api } from "../lib/api";
import { label, rupees } from "../lib/utils";
import { Button, Card, CardBody, CardHeader } from "../components/ui/ui";
import { ErrorBox, Loading, Stages } from "../components/shared";
import RejectionCard from "../components/RejectionCard";

// Plain-language status for the patient. No jargon, no internal scores.
export const PRE_HEADLINE = {
  APPROVED: "Good news: your pre-authorization is approved",
  REJECTED: "Your pre-authorization could not be approved",
  REVIEWER_QUEUE: "An insurance reviewer will look at your pre-authorization next",
  AI_REVIEW: "Your pre-authorization is being reviewed",
};
export const headline = (state, kind) => (kind === "preauth" && PRE_HEADLINE[state]) || HEADLINE[state];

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

const kb = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const when = (iso) => new Date(iso).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });

/** What the AI's own calculation says the claim will probably pay, before the reviewer has decided. */
function Estimate({ est, pre }) {
  return (
    <Card className="border-sky-200">
      <CardHeader title={pre ? "Expected cashless limit (estimate)" : "What this might mean for you (estimate)"} className="bg-sky-50/60" />
      <CardBody className="space-y-3 text-sm">
        <p>
          {pre ? "The insurer may authorise up to " : "The insurer may pay about "}<b className="text-emerald-700">{rupees(est.payable)}</b>
          {pre ? ". The hospital would collect the rest from you: " : " to the hospital. You may pay about "}<b>{rupees(est.patient_owes)}</b>.
        </p>
        {est.disallowed.length > 0 && (
          <ul className="space-y-1 text-slate-600">
            {est.disallowed.map((x, i) => <li key={i}>• {x.item}: {rupees(x.amount)} ({x.reason}, policy clause {x.clause_id})</li>)}
          </ul>
        )}
        <p className="rounded-lg bg-sky-50 px-3 py-2 text-xs text-sky-800">This is an estimate, not a decision. The amounts become final only when the insurer's reviewer approves the {pre ? "pre-authorization" : "claim"}.</p>
      </CardBody>
    </Card>
  );
}

/** Every document the hospital submitted for this claim, openable by the patient (their own claim only). */
function Documents({ claimId, docs, provider }) {
  const [error, setError] = useState(null);
  return (
    <Card>
      <CardHeader title={`Documents submitted (${docs.length})`} />
      <CardBody className="space-y-3">
        <p className="text-sm text-slate-500">These are the documents your hospital sent{provider ? ` to ${provider}` : ""} for this claim.</p>
        {docs.length === 0 ? (
          <p className="text-sm text-slate-500">No documents have been received yet.</p>
        ) : (
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
            {docs.map((x) => (
              <li key={x.name} className="flex items-center gap-3 px-3 py-2.5">
                <FileText size={18} className="shrink-0 text-teal-600" />
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium">{DOC_LABEL[x.type] || label(x.type)}</div>
                  <div className="truncate text-xs text-slate-400">{x.name} · {kb(x.size)} · received {when(x.uploaded_at)}</div>
                </div>
                <Button variant="outline" size="sm" onClick={() => api.openPatientDocument(claimId, x.name).catch(setError)}><Eye size={14} /> View</Button>
              </li>
            ))}
          </ul>
        )}
        <ErrorBox error={error} />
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

  if (!d) return error ? <div className="p-6"><ErrorBox error={error} /></div> : <Loading />;
  const bd = d.breakdown;
  const decided = ["APPROVED", "SETTLEMENT"].includes(d.state);   // the API only sends amounts once decided
  const owner = { Hospital: "the hospital", Reviewer: "an insurance reviewer", "TPA-AI": "Assura", Insurer: "the insurer", Patient: "you" }[d.owner] || d.owner;

  const content = (
    <div className="mx-auto max-w-xl space-y-4">
      <Card>
        <CardBody className="space-y-2">
          <p className="text-sm text-slate-500">
            {d.claim_type === "preauth" ? "Pre-authorization" : "Claim"} #{d.id} · {d.patient} · {d.hospital}
            {portal && d.provider_short && <> · {d.provider_short}</>}
          </p>
          <h1 className="text-2xl font-bold">{headline(d.state, d.claim_type)}</h1>
          <p className="text-slate-600">Right now: {d.pending_action.toLowerCase()}.</p>
          <p className="flex items-center gap-2 text-sm text-slate-500"><Clock size={14} /> This is waiting on {owner}.</p>
          {portal && (d.procedure || d.admission_date) && (
            <p className="text-sm text-slate-500">{[d.procedure, d.admission_date && `admitted ${d.admission_date}`, d.billed != null && `billed ${rupees(d.billed)}`].filter(Boolean).join(" · ")}</p>
          )}
          {d.tracker.delay_reason && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">This is taking longer than usual. {d.tracker.delay_reason}.</p>}
        </CardBody>
      </Card>
      <Card><CardHeader title="Where your claim is" /><CardBody><Stages stages={d.tracker.stages} /></CardBody></Card>
      {portal && d.estimate && !decided && <Estimate est={d.estimate} pre={d.claim_type === "preauth"} />}
      {decided && bd && (
        <Card>
          <CardHeader title="What this means for you" />
          <CardBody className="space-y-3 text-sm">
            <p>The insurer pays <b className="text-emerald-700">{rupees(bd.payable)}</b> to the hospital. You pay <b>{rupees(bd.patient_owes)}</b>.</p>
            {bd.disallowed.length > 0 && (
              <div>
                <p className="mb-1 text-slate-500">Why some charges are not covered:</p>
                <ul className="space-y-1 text-slate-600">
                  {bd.disallowed.map((x, i) => <li key={i}>• {x.item}: {rupees(x.amount)} ({x.reason}, policy clause {x.clause_id})</li>)}
                </ul>
              </div>
            )}
          </CardBody>
        </Card>
      )}
      {portal && d.rejection && <RejectionCard rej={d.rejection} provider={d.provider_name} />}
      {!portal && d.state === "REJECTED" && <p className="px-1 text-sm text-slate-600">You can ask your hospital or insurer to review this decision.</p>}
      {portal && <Documents claimId={d.id} docs={d.documents || []} provider={d.provider_short} />}
    </div>
  );

  if (portal) {
    return (
      <div className="space-y-4">
        <Link to="/patient" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-teal-700"><ArrowLeft size={14} /> My dashboard</Link>
        {content}
      </div>
    );
  }
  return (
    <div className="min-h-screen bg-gradient-to-b from-teal-50 to-slate-50">
      <div className="mx-auto max-w-xl space-y-4 px-4 py-8">
        <Link to="/track" className="flex items-center gap-2 text-lg font-bold text-teal-700"><ShieldCheck /> Assura · Claim status</Link>
        {content}
      </div>
    </div>
  );
}
