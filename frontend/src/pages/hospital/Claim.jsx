import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { BackLink } from "../../components/GlassNav";
import { AlertCircle, CheckCircle2, Clock, Eye, FileText, FileUp, MessageSquareText, Scale, X } from "lucide-react";
import { api } from "../../lib/api";
import { cn, dueLabel, kindLabel, label, niceDate, rupees, stageStamps } from "../../lib/utils";
import { Badge, Button, Card, CardBody, CardHeader } from "../../components/ui/ui";
import { ErrorBox, Loading, StateBadge, Timeline } from "../../components/shared";
import DocumentViewer from "../../components/DocumentViewer";
import DropZone from "../../components/DropZone";
import RejectionCard from "../../components/RejectionCard";
import { MoneySplit } from "../PatientView";
import { t, tx } from "../../lib/i18n";

const kb = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

export default function HospitalClaim() {
  const { id } = useParams();
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [viewing, setViewing] = useState(null);   // the document open in the floating viewer
  const [files, setFiles] = useState([]);
  useEffect(() => { api.hospitalClaim(id).then(setD).catch(setError); }, [id]);

  const upload = async () => {
    if (!files.length) return;
    setBusy(true);
    setError(null);
    try {
      setD(await api.hospitalAddDocs(id, files));
      setFiles([]);
    } catch (e) {
      setError(e);
    }
    setBusy(false);
  };

  if (!d) return error ? <ErrorBox error={error} retry /> : <Loading />;
  const bd = d.breakdown;
  const pre = d.claim_type === "preauth";
  const amount = pre ? d.estimated_cost : d.billed;
  const due = d.action_required ? dueLabel(d.tracker?.sla_due_at) : null;
  const missing = d.missing_docs || [];

  return (
    <div className="space-y-5">
      <div>
        <BackLink to="/hospital">{t(" Dashboard")}</BackLink>
        <div className="mt-1 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold">{kindLabel(d)} #{d.id} · {d.patient}</h1>
          <StateBadge state={d.state} />
          {d.provider_short && <Badge tone="blue">{d.provider_short}</Badge>}
        </div>
        <dl className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-sm text-slate-600">
          {[["Policy", d.policy_no], ["Procedure", d.procedure || d.diagnosis || "-"], ["Admitted", niceDate(d.admission_date)], [pre ? "Estimated" : "Billed", amount != null ? rupees(amount) : "-"]].map(([k, v]) => (
            <div key={k} className="flex gap-1.5"><dt>{t(k)}</dt><dd className="font-medium text-slate-900">{v}</dd></div>
          ))}
        </dl>
      </div>
      <ErrorBox error={error} />

      <Card>
        <CardBody className="py-6"><Timeline stages={d.tracker.stages} stamps={stageStamps(d.history)} owner={d.owner} /></CardBody>
      </Card>
      {d.tracker?.delay_reason && <p role="alert" className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-2.5 text-sm text-red-800"><AlertCircle size={16} aria-hidden="true" /> {tx(d.tracker.delay_reason)}</p>}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {d.action_required ? (
            <Card className="border-orange-300 ring-2 ring-orange-100">
              <CardHeader title={t("Action required")} right={due && <Badge tone={due.overdue ? "red" : due.soon ? "amber" : "slate"}><Clock size={11} aria-hidden="true" /> {due.text}</Badge>} className="bg-orange-50/60" />
              <CardBody className="space-y-4">
                <p className="font-medium text-orange-950">{tx(d.pending_action)}</p>
                {d.query_text && (
                  <blockquote className="flex gap-2 rounded-lg border-l-4 border-orange-400 bg-orange-50 px-3 py-2.5 text-sm text-slate-800">
                    <MessageSquareText size={16} className="mt-0.5 shrink-0 text-orange-600" aria-hidden="true" />
                    <span><span className="block text-xs font-semibold uppercase tracking-wide text-orange-800">{t("Question from the insurer")}</span>{d.query_text}</span>
                  </blockquote>
                )}
                {missing.length > 0 && (
                  <div>
                    <p className="mb-1.5 text-sm font-medium text-slate-800">{t("Still needed")}</p>
                    <ul className="space-y-1.5">
                      {missing.map((m) => (
                        <li key={m} className="flex items-center gap-2 rounded-lg bg-white px-3 py-2 text-sm ring-1 ring-inset ring-slate-200">
                          <span className="h-4 w-4 shrink-0 rounded-full border-2 border-orange-400" aria-hidden="true" /> {label(m)}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <DropZone onFiles={(f) => setFiles((cur) => [...cur, ...f])} title={t("Drop the documents here or click to browse")} />
                {files.length > 0 && (
                  <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white text-sm">
                    {files.map((f, i) => (
                      <li key={i} className="flex items-center gap-2 px-3 py-1.5">
                        <FileText size={15} className="shrink-0 text-slate-500" aria-hidden="true" />
                        <span className="min-w-0 flex-1 truncate">{f.name} <span className="text-xs text-slate-600">{kb(f.size)}</span></span>
                        <button type="button" aria-label={t("Remove {name}", { name: f.name })} onClick={() => setFiles(files.filter((_, j) => j !== i))} className="flex h-9 w-9 items-center justify-center rounded-md text-slate-500 hover:bg-red-50 hover:text-red-600"><X size={16} aria-hidden="true" /></button>
                      </li>
                    ))}
                  </ul>
                )}
                <Button disabled={!files.length} loading={busy} onClick={upload} size="lg" className="w-full sm:w-auto">
                  <FileUp size={16} aria-hidden="true" /> {busy ? t("Re-reviewing...") : t("Upload and re-review")}
                </Button>
              </CardBody>
            </Card>
          ) : (
            <Card>
              <CardBody className="flex items-center gap-3 text-sm text-slate-700">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-emerald-600"><CheckCircle2 size={20} aria-hidden="true" /></span>
                <span><b className="text-slate-900">{t("Nothing is needed from you right now.")}</b> {tx(d.pending_action)}.</span>
              </CardBody>
            </Card>
          )}

          {d.appeal && (
            <Card><CardBody className="flex items-center gap-3 text-sm text-slate-700">
              <Scale size={20} className="shrink-0 text-teal-600" aria-hidden="true" />
              <span>{t({ open: "The patient has appealed the rejection. A different reviewer is deciding; you do not need to do anything unless they ask.", approved: "The patient's appeal was accepted.", rejected: "The patient's appeal was not accepted." }[d.appeal])}</span>
            </CardBody></Card>
          )}
          {d.rejection && <RejectionCard rej={d.rejection} audience="hospital" provider={d.provider_name} />}

          {bd && (
            <Card>
              <CardHeader title={pre ? t("Cashless limit") : t("Settlement")} />
              <CardBody className="space-y-4">
                <dl className="grid grid-cols-3 gap-3 text-center">
                  {[[pre ? "Estimated cost" : "Billed", bd.claimed, "text-slate-900"], [pre ? "Limit approved" : "Insurer pays", bd.payable, "text-emerald-700"], ["Collect from patient", bd.patient_owes, "text-slate-900"]].map(([k, v, c]) => (
                    <div key={k} className="rounded-lg bg-slate-50 p-3">
                      <dd className={cn("tabular text-lg font-bold", c)}>{rupees(v)}</dd>
                      <dt className="text-xs text-slate-600">{t(k)}</dt>
                    </div>
                  ))}
                </dl>
                <MoneySplit pays={bd.payable} owes={bd.patient_owes} paysLabel={pre ? "Insurer covers" : "Insurer pays"} owesLabel="Collect from patient" />
                {bd.disallowed.length > 0 && (
                  <ul className="space-y-2 border-t border-slate-100 pt-3">
                    {bd.disallowed.map((x, i) => (
                      <li key={i} className="flex items-start justify-between gap-3 text-sm">
                        <span className="min-w-0"><span className="font-medium text-slate-900">{x.item}</span><span className="block text-xs text-slate-600">{t("{label} · clause {clause_id}", { label: label(x.reason), clause_id: x.clause_id })}</span></span>
                        <span className="tabular shrink-0 font-medium">{rupees(x.amount)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardBody>
            </Card>
          )}
        </div>

        <div className="space-y-5">
          <Card>
            <CardHeader title={t("Documents ({length})", { length: d.documents.length })} />
            <ul className="divide-y divide-slate-100 text-sm">
              {d.documents.length === 0 && <li className="px-5 py-4 text-slate-600">{t("No documents yet.")}</li>}
              {d.documents.map((x) => (
                <li key={x.id} className="flex items-center gap-2.5 px-5 py-3">
                  <FileText size={16} className="shrink-0 text-teal-600" aria-hidden="true" />
                  <span className="min-w-0 flex-1"><span className="block font-medium text-slate-900">{label(x.type)}</span><span className="block truncate text-xs text-slate-600">{x.file}</span></span>
                  <Button variant="outline" size="sm" onClick={() => setViewing(x)} aria-label={t("View {v0}", { v0: label(x.type) })}><Eye size={14} aria-hidden="true" />{t(" View")}</Button>
                </li>
              ))}
            </ul>
          </Card>
          {viewing && <DocumentViewer title={label(viewing.type)} fileName={viewing.file} load={() => api.hospitalDocumentBlob(d.id, viewing.id)} onClose={() => setViewing(null)} />}
          {d.messages.length > 0 && (
            <Card>
              <CardHeader title={t("Messages from the insurer")} />
              <CardBody className="space-y-2">{d.messages.map((m, i) => <p key={i} className="rounded-lg bg-slate-50 p-3 text-sm">{m.text}</p>)}</CardBody>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
