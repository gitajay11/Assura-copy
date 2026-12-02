import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, ArrowLeft, BookOpen, CheckCircle2, ExternalLink, FileText, ShieldAlert, UserRound, XCircle } from "lucide-react";
import { api } from "../lib/api";
import { cn, isPre, kindLabel, label, rupees } from "../lib/utils";
import { Badge, Button, Card, CardBody, CardHeader, Input, Textarea } from "../components/ui/ui";
import { ConfChip, ErrorBox, Loading, Meter, RecBadge, Stages, StateBadge } from "../components/shared";

const AGREES = {
  approve: ["APPROVE", "PARTIAL", "AUTO_READY"],
  reject: ["REJECT", "REIMBURSEMENT"],
  query: ["QUERY"],
};
const ORDER = { FAIL: 0, REVIEW: 1, PASS: 2 };

export default function ClaimDetail() {
  const { id } = useParams();
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.claim(id).then(setD).catch(setError);
  }, [id]);

  const run = async (fn) => {
    setBusy(true);
    setError(null);
    try {
      setD(await fn());
    } catch (e) {
      setError(e);
    }
    setBusy(false);
  };

  if (!d) return error ? <ErrorBox error={error} /> : <Loading />;
  const ev = d.evaluation || {};
  const dec = ev.decision;

  return (
    <div className="space-y-5">
      <div>
        <Link to="/console" className="mb-2 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-teal-700"><ArrowLeft size={14} /> All claims</Link>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold">{kindLabel(d)} #{d.id} · {d.patient || "Unknown patient"}</h1>
          <StateBadge state={d.state} />
          <Badge tone="teal"><UserRound size={12} className="mr-1" /> Owner: {d.owner}</Badge>
          {d.provider_name && <Badge tone="blue">{d.provider_name}</Badge>}
          <Link to={`/track/${d.id}`} target="_blank" className="ml-auto inline-flex items-center gap-1 text-sm text-teal-700 hover:underline">
            Patient view <ExternalLink size={13} />
          </Link>
        </div>
        <p className="mt-1 text-sm text-slate-500">{d.pending_action} · {d.hospital} · policy {d.policy_no}</p>
        {d.tracker?.delay_reason && <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{d.tracker.delay_reason}</p>}
      </div>
      <ErrorBox error={error} />

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {dec && <Recommendation dec={dec} final={ev.final} />}
          {dec?.breakdown && <Breakdown bd={dec.breakdown} pre={isPre(d)} />}
          {ev.missing_docs?.length > 0 && (
            <Card><CardBody className="text-sm text-orange-700">
              <b>Missing documents:</b> {ev.missing_docs.map(label).join(", ")}. Coverage rules run once these arrive.
            </CardBody></Card>
          )}
          {d.flags.length > 0 && <Flags flags={d.flags} />}
          {ev.rule_results?.length > 0 && <Rules rules={ev.rule_results} />}
          <Extracted d={d} />
          <Audit audit={d.audit} />
        </div>

        <div className="space-y-5">
          {d.state === "REVIEWER_QUEUE" && <ReviewerPanel d={d} busy={busy} run={run} />}
          {d.state === "AWAITING_HOSPITAL" && <HospitalPanel d={d} busy={busy} run={run} />}
          {d.state === "APPROVED" && !isPre(d) && (
            <Card><CardBody><Button className="w-full" disabled={busy} onClick={() => run(() => api.settle(d.id))}>Release settlement</Button></CardBody></Card>
          )}
          <Card>
            <CardHeader title="Progress" />
            <CardBody><Stages stages={d.tracker.stages} /></CardBody>
          </Card>
          {d.messages.length > 0 && (
            <Card>
              <CardHeader title="Messages sent" />
              <CardBody className="space-y-3">
                {d.messages.map((m, i) => (
                  <div key={i} className="rounded-lg bg-slate-50 p-3 text-sm">
                    <div className="mb-1 text-xs uppercase text-slate-500">To {m.audience}</div>{m.text}
                  </div>
                ))}
              </CardBody>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

export function Recommendation({ dec, final }) {
  return (
    <Card>
      <CardHeader title="AI recommendation" right={<RecBadge rec={dec.recommendation} />} />
      <CardBody className="space-y-4">
        <div className="grid grid-cols-2 gap-6">
          <div>
            <div className="mb-1 flex justify-between text-xs text-slate-500"><span>Extraction confidence</span><b>{Math.round(dec.confidence * 100)}%</b></div>
            <Meter value={dec.confidence} />
          </div>
          <div>
            <div className="mb-1 flex justify-between text-xs text-slate-500"><span>Risk</span><b>{Math.round(dec.risk_score * 100)}%</b></div>
            <Meter value={dec.risk_score} invert />
          </div>
        </div>
        <p className="text-sm leading-relaxed text-slate-700">{dec.explanation}</p>
        <p className={cn("text-xs", dec.needs_reviewer ? "text-amber-700" : "text-emerald-700")}>
          {dec.needs_reviewer ? "Needs reviewer attention." : "Clean claim: high confidence, no flags. Ready for one-click approval."} A human makes the final decision.
        </p>
        {final && <p className="rounded-lg bg-slate-100 px-3 py-2 text-sm">Final decision by <b>{final.reviewer}</b>: <b>{label(final.action)}</b></p>}
      </CardBody>
    </Card>
  );
}

export function Breakdown({ bd, pre }) {
  return (
    <Card>
      <CardHeader title={pre ? "Cashless limit (estimate-based)" : "Payable breakdown"} />
      <CardBody>
        <table className="w-full text-sm">
          <tbody>
            <tr><td className="py-1.5">{pre ? "Estimated cost (from the pre-authorisation form)" : "Claimed amount"}</td><td></td><td className="text-right font-medium">{rupees(bd.claimed)}</td></tr>
            {bd.disallowed.map((x, i) => (
              <tr key={i} className="border-t border-slate-100 text-slate-600">
                <td className="py-1.5">{x.item}<div className="text-xs text-slate-500">{label(x.reason)}</div></td>
                <td className="px-2"><Badge>cl. {x.clause_id}</Badge></td>
                <td className="text-right text-red-600">- {rupees(x.amount)}</td>
              </tr>
            ))}
            <tr className="border-t-2 border-slate-200 font-semibold"><td className="py-2">{pre ? "Cashless limit" : "Insurer pays"}</td><td></td><td className="text-right text-emerald-700">{rupees(bd.payable)}</td></tr>
            <tr className="text-slate-600"><td className="py-1">Patient owes</td><td></td><td className="text-right">{rupees(bd.patient_owes)}</td></tr>
          </tbody>
        </table>
      </CardBody>
    </Card>
  );
}

const SEV = { high: "red", medium: "amber", low: "slate" };
export function Flags({ flags }) {
  return (
    <Card>
      <CardHeader title={`Flags (${flags.length})`} />
      <CardBody className="space-y-3">
        {flags.map((f, i) => (
          <div key={i} className="flex gap-3 text-sm">
            <AlertTriangle size={18} className="mt-0.5 shrink-0 text-amber-500" />
            <div>
              <div className="flex items-center gap-2"><Badge tone={SEV[f.severity]}>{f.kind}</Badge><span>{f.message}</span></div>
              {f.evidence && <div className="mt-1 text-xs text-slate-500">{f.evidence}</div>}
            </div>
          </div>
        ))}
      </CardBody>
    </Card>
  );
}

/** `onShow(rule)` (optional) lets a host highlight the evidence for a rule, e.g. the matching bill lines in the workspace. */
export function Rules({ rules, onShow, activeId, canShow }) {
  const [open, setOpen] = useState({});
  const sorted = [...rules].sort((a, b) => ORDER[a.status] - ORDER[b.status]);
  return (
    <Card>
      <CardHeader title="Policy rules (each cites its clause)" />
      <ul className="divide-y divide-slate-100">
        {sorted.map((r) => (
          <li key={r.rule_id} className={cn("px-5 py-3 text-sm", activeId === r.rule_id && "bg-teal-50/70 ring-1 ring-inset ring-teal-200")}>
            <div className="flex items-start gap-3">
              {r.status === "PASS" ? <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-500" />
                : r.status === "FAIL" ? <XCircle size={18} className="mt-0.5 shrink-0 text-red-500" />
                : <AlertTriangle size={18} className="mt-0.5 shrink-0 text-amber-500" />}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{label(r.rule_id.slice(4).toLowerCase())}</span>
                  <Badge tone={r.status === "PASS" ? "green" : r.status === "FAIL" ? "red" : "amber"}>{r.status}</Badge>
                  <button onClick={() => setOpen({ ...open, [r.rule_id]: !open[r.rule_id] })} className="inline-flex items-center gap-1 text-xs text-teal-700 hover:underline">
                    <BookOpen size={12} /> clause {r.clause_id}
                  </button>
                  {onShow && (canShow ? canShow(r) : r.status !== "PASS") && (
                    <button onClick={() => onShow(r)} aria-pressed={activeId === r.rule_id} className="inline-flex items-center gap-1 rounded-md bg-teal-600 px-2 py-0.5 text-xs font-medium text-white hover:bg-[#075985]">
                      Show evidence
                    </button>
                  )}
                  <span className="ml-auto text-xs text-slate-500">conf {Math.round(r.confidence * 100)}%</span>
                </div>
                <p className={cn("mt-1", r.status === "PASS" ? "text-slate-500" : "text-slate-700")}>{r.evidence}</p>
                {open[r.rule_id] && (
                  <blockquote className="mt-2 border-l-4 border-teal-300 bg-teal-50/50 px-3 py-2 text-xs italic text-slate-600">
                    “{r.clause_text}” <span className="not-italic text-slate-500">— Policy clause {r.clause_id}</span>
                  </blockquote>
                )}
              </div>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const MONEY_FIELDS = new Set(["room_rent_per_day", "bill_total", "estimated_cost"]);

export function Extracted({ d }) {
  const fields = (d.claim.fields || []).filter((f) => f.value !== null && f.value !== undefined);
  const bill = d.documents.find((x) => x.type === "bill")?.extracted;
  const hit = {};
  (d.evaluation?.decision?.breakdown?.disallowed || []).forEach((x) => (hit[x.item] = x));
  return (
    <Card>
      <CardHeader title="Extracted data" />
      <CardBody className="space-y-5">
        {d.documents.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {d.documents.map((x) => (
              <button key={x.id} onClick={() => api.openInsurerDocument(d.id, x.id).catch((e) => alert(e.message))} className="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 text-xs font-medium text-teal-700 hover:border-teal-300 hover:bg-teal-50">
                <FileText size={12} aria-hidden="true" /> {label(x.type)}
              </button>
            ))}
          </div>
        )}
        <dl className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {fields.map((f) => (
            <div key={f.name} className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] items-start gap-x-3 px-3 py-2 text-sm">
              <dt className="pt-0.5 text-xs text-slate-600">{label(f.name)}</dt>
              <dd className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                <span className="min-w-0 break-words font-medium text-slate-900">{MONEY_FIELDS.has(f.name) && !isNaN(Number(f.value)) ? rupees(Number(f.value)) : String(f.value)}</span>
                <ConfChip value={f.confidence} />
              </dd>
            </div>
          ))}
        </dl>
        {bill?.bill_lines?.length > 0 && (
          <div>
            <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-600">Bill lines</h3>
            <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
              {bill.bill_lines.map((l, i) => (
                <li key={i} className={cn("flex items-start justify-between gap-3 px-3 py-2", hit[l.description] && "bg-red-50/60")}>
                  <span className="min-w-0">
                    <span className="block break-words text-slate-900">{l.description}</span>
                    <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-slate-600">
                      {label(l.category)} · qty {l.qty}
                      {hit[l.description] && <Badge tone="red">cl. {hit[l.description].clause_id}</Badge>}
                    </span>
                  </span>
                  <span className="tabular shrink-0 font-medium text-slate-900">{rupees(l.amount)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

export function Audit({ audit }) {
  return (
    <Card>
      <CardHeader title="Audit trail" />
      <ul className="divide-y divide-slate-100 text-sm">
        {audit.map((a, i) => (
          <li key={i} className="px-5 py-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-slate-500">{new Date(a.ts.endsWith("Z") || a.ts.includes("+") ? a.ts : a.ts + "Z").toLocaleString()}</span>
              <Badge>{a.actor}</Badge>
              <span className="font-medium">{label(a.action)}</span>
              {(a.before || a.after) && <span className="text-slate-500">{a.before && `${a.before} → `}{a.after}</span>}
            </div>
            {a.reason && <div className="mt-0.5 text-xs text-slate-500">{a.reason}</div>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function ReviewerPanel({ d, busy, run }) {
  const [reviewer, setReviewer] = useState("Reviewer");
  const [reason, setReason] = useState("");
  const [queryText, setQueryText] = useState("");
  const [patientNote, setPatientNote] = useState("");
  const rec = d.recommendation;
  const needsReason = (a) => !AGREES[a].includes(rec);
  const tooLong = patientNote.length > 1000;
  // the findings the patient will see anyway; offered as a starting point the reviewer can edit
  const findings = (d.evaluation?.rule_results || []).filter((r) => r.status !== "PASS" && ["R01", "R02", "R03", "R04", "R05", "R09"].includes(r.rule_id.slice(0, 3))).map((r) => r.evidence.replace(" Reviewer to confirm the link.", ""));
  const [confirmRisk, setConfirmRisk] = useState(false);
  const act = (action, extra = {}) => run(() => api.decide(d.id, { action, reviewer, reason, query_text: queryText, patient_note: action === "reject" ? patientNote : "", ...extra }));
  // a second, explicit check before approving anything the engines scored as high risk (the server enforces it too)
  const approve = () => (d.high_risk ? setConfirmRisk(true) : act("approve"));
  return (
    <Card className="border-teal-300 ring-2 ring-teal-100">
      <CardHeader title="Your decision" />
      <CardBody className="space-y-3">
        <p className="text-sm text-slate-600">AI recommends <RecBadge rec={rec} />. Your decision is final and is recorded in the audit trail.</p>
        <Input value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Your name" />
        <Textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Internal reason (required if you disagree with the AI; audit trail only)" />
        <Textarea rows={2} value={queryText} onChange={(e) => setQueryText(e.target.value)} placeholder="Question for the hospital (for a query)" />
        <div className="space-y-1 rounded-lg border border-red-100 bg-red-50/40 p-3">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-red-800">If rejecting: explanation for the patient (optional)</span>
            {findings.length > 0 && <button type="button" onClick={() => setPatientNote(findings.join(" "))} className="text-teal-700 hover:underline">Draft from findings</button>}
          </div>
          <Textarea rows={3} value={patientNote} onChange={(e) => setPatientNote(e.target.value)}
            placeholder="Plain words for the patient. Shown in their portal together with the policy rules that applied." />
          <div className={`text-right text-xs ${tooLong ? "text-red-600" : "text-slate-500"}`}>{patientNote.length}/1000 · not visible if you approve or raise a query</div>
        </div>
        <div className="grid gap-2">
          <Button disabled={busy || (needsReason("approve") && !reason.trim())} onClick={approve}>
            {isPre(d) ? "Authorize" : "Approve"}{d.evaluation?.decision?.breakdown ? ` ${rupees(d.evaluation.decision.breakdown.payable)}` : ""}
          </Button>
          <Button variant="warn" disabled={busy || !queryText.trim() || (needsReason("query") && !reason.trim())} onClick={() => act("query")}>Raise query to hospital</Button>
          <Button variant="danger" disabled={busy || tooLong || (needsReason("reject") && !reason.trim())} onClick={() => act("reject")}>Reject</Button>
        </div>
      </CardBody>
      {confirmRisk && <RiskConfirm d={d} pre={isPre(d)} onCancel={() => setConfirmRisk(false)} onConfirm={() => { setConfirmRisk(false); act("approve", { confirm_high_risk: true }); }} />}
    </Card>
  );
}

/** Second validation before approving a high-risk claim. Shows why it is risky; nothing happens until the reviewer confirms. */
function RiskConfirm({ d, pre, onCancel, onConfirm }) {
  useEffect(() => {
    const esc = (e) => e.key === "Escape" && onCancel();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onCancel]);
  const reasons = [
    ...(d.flags || []).map((f) => f.message),
    ...((d.evaluation?.rule_results || []).filter((r) => r.status !== "PASS").map((r) => r.evidence)),
  ].slice(0, 4);
  const pct = Math.round(d.risk_score * 100);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4" role="dialog" aria-modal="true" aria-labelledby="risk-title" onClick={onCancel}>
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-red-100 text-red-600"><ShieldAlert size={22} /></span>
          <div>
            <h2 id="risk-title" className="text-lg font-semibold text-slate-900">The risk is high. Are you sure you want to proceed?</h2>
            <p className="mt-1 text-sm text-slate-600">
              This claim has a risk score of <b className="text-red-700">{pct}%</b>, above the 40% level. {pre ? "Authorizing" : "Approving"} it is
              recorded in the audit trail with your confirmation.
            </p>
          </div>
        </div>
        {reasons.length > 0 && (
          <ul className="mt-4 space-y-1.5 rounded-lg bg-red-50/60 p-3 text-xs text-slate-700">
            {reasons.map((r, i) => <li key={i} className="flex gap-2"><AlertTriangle size={13} className="mt-0.5 shrink-0 text-red-500" /><span>{r}</span></li>)}
          </ul>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="outline" onClick={onCancel} autoFocus>Go back</Button>
          <Button variant="danger" onClick={onConfirm}>Yes, {pre ? "authorize" : "approve"} anyway</Button>
        </div>
      </div>
    </div>
  );
}

export function HospitalPanel({ d, busy, run }) {
  const ref = useRef();
  return (
    <Card className="border-orange-300">
      <CardHeader title="Hospital action" />
      <CardBody className="space-y-3">
        <p className="text-sm text-slate-600">{d.pending_action}</p>
        <input ref={ref} type="file" multiple accept=".pdf,.jpg,.jpeg,.png" className="block w-full text-sm" />
        <Button variant="outline" disabled={busy} className="w-full" onClick={() => ref.current.files.length && run(() => api.addDocs(d.id, ref.current.files))}>
          Upload and re-review
        </Button>
      </CardBody>
    </Card>
  );
}
