import { useState } from "react";
import ThemeToggle from "../components/ThemeToggle";
import { Link } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { api } from "../lib/api";
import { timeAgo } from "../lib/utils";
import { Button, Card, CardBody, CardHeader, Input } from "../components/ui/ui";
import { ErrorBox, StateBadge } from "../components/shared";
import { t } from "../lib/i18n";

export default function PatientLookup() {
  const [policy, setPolicy] = useState("");
  const [dob, setDob] = useState("");
  const [claims, setClaims] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const go = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setClaims(null);
    try {
      setClaims(await api.patientLookup(policy, dob));
    } catch (err) {
      setError(err);
    }
    setBusy(false);
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-teal-50 to-slate-50">
      <div className="mx-auto max-w-xl space-y-4 px-4 py-10">
        <div className="flex items-center justify-between"><Link to="/" className="flex items-center gap-2 text-lg font-bold text-teal-700"><ShieldCheck />{t(" Assura · Track my claim")}</Link><ThemeToggle /></div>
        <Card>
          <CardBody>
            <form onSubmit={go} className="space-y-3">
              <p className="text-sm text-slate-600">{t("Enter your policy number and date of birth to see your claims.")}</p>
              <div>
                <label className="mb-1 block text-xs text-slate-500">{t("Policy number")}</label>
                <Input value={policy} onChange={(e) => setPolicy(e.target.value)} placeholder={t("ASR-HLT-22-0107")} required />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-500">{t("Date of birth")}</label>
                <Input type="date" value={dob} onChange={(e) => setDob(e.target.value)} required />
              </div>
              <Button disabled={busy} className="w-full">{busy ? t("Searching...") : t("Find my claims")}</Button>
            </form>
          </CardBody>
        </Card>
        <ErrorBox error={error} />
        {claims && (
          <Card>
            <CardHeader title={t("Your claims")} />
            {claims.length === 0 ? (
              <p className="p-5 text-sm text-slate-500">{t("No claims have been raised on this policy yet.")}</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {claims.map((c) => (
                  <li key={c.id}>
                    <Link to={`/track/${c.id}`} className="block px-5 py-3 hover:bg-teal-50/40">
                      <div className="flex items-center justify-between">
                        <span className="font-medium">{t("Claim #{id} · {hospital}", { id: c.id, hospital: c.hospital })}</span>
                        <StateBadge state={c.state} />
                      </div>
                      <div className="mt-1 text-xs text-slate-500">{t("Admitted ")}{c.admission_date || "-"}{t(" · {pending_action} · updated {timeAgo}", { pending_action: c.pending_action, timeAgo: timeAgo(c.updated_at) })}</div>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        )}
        <p className="text-center text-xs text-slate-500">{t("Demo tip: try policy ASR-HLT-22-0107 with date of birth 1990-03-08.")}</p>
        <p className="text-center text-sm text-slate-500">{t("Want all your policies and claims in one place? ")}<Link to="/patient" className="font-medium text-teal-700 hover:underline">{t("Sign in to the patient portal")}</Link></p>
      </div>
    </div>
  );
}
