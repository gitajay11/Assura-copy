import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { FileText, FileUp } from "lucide-react";
import { api } from "../../lib/api";
import { kindLabel, label, rupees, timeAgo } from "../../lib/utils";
import { Button, Card, CardBody, CardHeader } from "../../components/ui/ui";
import { ErrorBox, Loading, Stages, StateBadge } from "../../components/shared";
import RejectionCard from "../../components/RejectionCard";

export default function HospitalClaim() {
  const { id } = useParams();
  const ref = useRef();
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.hospitalClaim(id).then(setD).catch(setError); }, [id]);

  const upload = async () => {
    if (!ref.current.files.length) return;
    setBusy(true);
    setError(null);
    try {
      setD(await api.hospitalAddDocs(id, ref.current.files));
    } catch (e) {
      setError(e);
    }
    setBusy(false);
  };

  if (!d) return error ? <ErrorBox error={error} /> : <Loading />;
  const bd = d.breakdown;
  return (
    <div className="space-y-5">
      <div>
        <Link to="/hospital" className="text-sm text-slate-500 hover:text-teal-700">← Dashboard</Link>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold">{kindLabel(d)} #{d.id} · {d.patient}</h1>
          <StateBadge state={d.state} />
        </div>
        <p className="mt-1 text-sm text-slate-500">
          {d.policy_no} · {d.procedure || d.diagnosis || "-"} · admitted {d.admission_date || "-"} · {d.claim_type === "preauth" ? "estimated" : "billed"} {(d.claim_type === "preauth" ? d.estimated_cost : d.billed) != null ? rupees(d.claim_type === "preauth" ? d.estimated_cost : d.billed) : "-"} · now with {d.owner}
        </p>
        {d.tracker?.delay_reason && <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{d.tracker.delay_reason}</p>}
      </div>
      <ErrorBox error={error} />
      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {d.action_required ? (
            <Card className="border-orange-300">
              <CardHeader title="Action required" />
              <CardBody className="space-y-3">
                <p className="text-sm font-medium text-orange-800">{d.pending_action}</p>
                {d.query_text && <p className="rounded-lg bg-orange-50 px-3 py-2 text-sm">Query from the insurer: “{d.query_text}”</p>}
                <input ref={ref} type="file" multiple accept=".pdf,.jpg,.jpeg,.png" className="block w-full text-sm" />
                <Button disabled={busy} onClick={upload}><FileUp size={16} /> {busy ? "Re-reviewing..." : "Upload and re-review"}</Button>
              </CardBody>
            </Card>
          ) : (
            <Card><CardBody className="text-sm text-slate-600">{d.pending_action}. Nothing is needed from you right now.</CardBody></Card>
          )}
          {d.rejection && <RejectionCard rej={d.rejection} audience="hospital" provider={d.provider_name} />}
          {bd && (
            <Card>
              <CardHeader title={d.claim_type === "preauth" ? "Cashless limit" : "Settlement"} />
              <CardBody className="space-y-3 text-sm">
                <div className="flex justify-between"><span>{d.claim_type === "preauth" ? "Estimated cost" : "Billed"}</span><b>{rupees(bd.claimed)}</b></div>
                <div className="flex justify-between"><span>{d.claim_type === "preauth" ? "Cashless limit approved" : "Insurer pays"}</span><b className="text-emerald-700">{rupees(bd.payable)}</b></div>
                <div className="flex justify-between"><span>Collect from patient</span><b>{rupees(bd.patient_owes)}</b></div>
                <ul className="space-y-1 border-t border-slate-100 pt-3 text-xs text-slate-600">
                  {bd.disallowed.map((x, i) => <li key={i}>• {x.item}: {rupees(x.amount)} ({label(x.reason)}, clause {x.clause_id})</li>)}
                </ul>
              </CardBody>
            </Card>
          )}
          <Card>
            <CardHeader title="Documents" />
            <ul className="divide-y divide-slate-100 text-sm">
              {d.documents.map((x) => (
                <li key={x.id}>
                  <button onClick={() => api.openHospitalDocument(d.id, x.id).catch(setError)} className="flex w-full items-center gap-2 px-5 py-2.5 text-left text-teal-700 hover:bg-slate-50">
                    <FileText size={14} /> {label(x.type)} <span className="text-xs text-slate-400">{x.file}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
        </div>
        <div className="space-y-5">
          <Card><CardHeader title="Progress" /><CardBody><Stages stages={d.tracker.stages} /></CardBody></Card>
          {d.messages.length > 0 && (
            <Card>
              <CardHeader title="Messages from the insurer" />
              <CardBody className="space-y-2">{d.messages.map((m, i) => <p key={i} className="rounded-lg bg-slate-50 p-3 text-sm">{m.text}</p>)}</CardBody>
            </Card>
          )}
          <Card>
            <CardHeader title="History" />
            <ul className="divide-y divide-slate-100 text-xs">
              {d.history.map((x, i) => <li key={i} className="flex justify-between px-5 py-2"><span>{label(x.state)}</span><span className="text-slate-400">{timeAgo(x.ts)}</span></li>)}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}
