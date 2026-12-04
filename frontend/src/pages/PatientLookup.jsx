import { useState } from "react";
import ThemeToggle from "../components/ThemeToggle";
import { BackLink, GlassBackdrop, GlassHeader } from "../components/GlassNav";
import { Link } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { api, patientAuth } from "../lib/api";
import DatePicker, { todayIso } from "../components/DatePicker";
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
  const signedIn = !!patientAuth.get()?.token;   // a signed-in patient came from their dashboard, so back goes there

  const go = async (e) => {
    e.preventDefault();
    if (!dob) { setError({ message: t("Choose your date of birth") }); return; }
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
    <div className="relative min-h-screen overflow-x-clip">
      <GlassBackdrop />
      <GlassHeader>
        <Link to="/" className="flex items-center gap-2 text-lg font-bold text-teal-700"><ShieldCheck />{t(" Assura · Track my claim")}</Link>
        <ThemeToggle />
      </GlassHeader>
      <div className="mx-auto grid max-w-[1440px] items-start gap-6 px-4 pb-12 pt-28 sm:px-6 lg:grid-cols-[26rem_minmax(0,1fr)] lg:gap-8 lg:px-8">
       <div className="space-y-4 lg:sticky lg:top-28">
        {signedIn ? <BackLink to="/patient">{t("Back")}</BackLink> : <BackLink to="/">{t(" All portals")}</BackLink>}
        <Card className="bg-white/75 backdrop-blur-md">
          <CardBody>
            <form onSubmit={go} className="space-y-3">
              <p className="text-sm text-slate-600">{t("Enter your policy number and date of birth to see your claims.")}</p>
              <div>
                <label className="mb-1 block text-xs text-slate-500">{t("Policy number")}</label>
                <Input value={policy} onChange={(e) => setPolicy(e.target.value)} placeholder={t("ASR-HLT-22-0107")} required />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-500">{t("Date of birth")}</label>
                <DatePicker label={t("Date of birth")} placeholder={t("Select date of birth")} max={todayIso()} value={dob} onChange={setDob} clearable={false} className="bg-white/80" />
              </div>
              <Button disabled={busy} className="w-full">{busy ? t("Searching...") : t("Find my claims")}</Button>
            </form>
          </CardBody>
        </Card>
        <p className="text-center text-xs text-slate-600">{t("Demo tip: try policy ASR-HLT-22-0107 with date of birth 1990-03-08.")}</p>
        <p className="text-center text-sm text-slate-600">{t("Want all your policies and claims in one place? ")}<Link to="/patient" className="font-medium text-teal-700 hover:underline">{t("Sign in to the patient portal")}</Link></p>
       </div>
       <div className="space-y-4">
        <ErrorBox error={error} />
        {!claims && !error && (
          <Card className="bg-white/60 backdrop-blur-md">
            <CardHeader title={t("Your claims")} />
            <p className="p-5 text-sm text-slate-600">{t("Enter your policy number and date of birth to see your claims.")}</p>
          </Card>
        )}
        {claims && (
          <Card className="bg-white/80 backdrop-blur-md">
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
       </div>
      </div>
    </div>
  );
}
