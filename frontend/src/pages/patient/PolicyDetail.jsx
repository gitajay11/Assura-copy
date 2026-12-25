import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { BackLink } from "../../components/GlassNav";
import { Building2, CalendarDays, FileText, Hourglass, ShieldCheck, Stethoscope } from "lucide-react";
import { api } from "../../lib/api";
import { rupees } from "../../lib/utils";
import { Badge, Card, CardBody, CardHeader } from "../../components/ui/ui";
import { ErrorBox, Loading } from "../../components/shared";
import { ClaimCard, CoverRing, niceDate } from "./Dashboard";
import DownloadButton from "../../components/DownloadButton";
import { t, tx } from "../../lib/i18n";

const Fact = ({ label, children }) => (
  <div>
    <dt className="text-xs font-medium uppercase tracking-wide text-slate-600">{label}</dt>
    <dd className="mt-0.5 text-sm font-semibold text-slate-900">{children}</dd>
  </div>
);

/** One row of "what the plan gives you": headline value, a plain sentence, and the clause it comes from. */
const Term = ({ term }) => (
  <li className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 py-3">
    <div className="min-w-0 flex-1">
      <p className="text-sm font-semibold text-slate-900">{tx(term.label)}</p>
      <p className="text-xs text-slate-600">{tx(term.detail)}</p>
    </div>
    <div className="text-right">
      <p className="tabular text-sm font-bold text-teal-700">{tx(term.value)}</p>
      <p className="text-[11px] text-slate-500">{t("Clause {clause_id}", { clause_id: term.clause_id })}</p>
    </div>
  </li>
);

const Title = ({ icon: Icon, children }) => (
  <span className="inline-flex items-center gap-2"><Icon size={16} aria-hidden="true" /> {children}</span>
);

/** Full details of one of the patient's own policies. */
export default function PatientPolicy() {
  const { policyNo } = useParams();
  const [p, setP] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setP(null);
    api.patientMyPolicy(policyNo).then(setP).catch(setError);
  }, [policyNo]);

  if (!p) return error ? <ErrorBox error={error} retry /> : <Loading />;
  const sections = [...new Set(p.clauses.map((c) => c.section))];

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      <BackLink to="/patient/profile">{t(" Back to my policies")}</BackLink>

      <section className="fade-up rounded-2xl bg-gradient-to-br from-[#0c4a6e] via-[#075985] to-[#0369a1] p-6 text-white shadow-lg shadow-sky-900/10 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="inline-flex items-center gap-1.5 text-sm font-medium text-[#e0f2fe]"><ShieldCheck size={16} aria-hidden="true" /> {p.provider_name}</p>
            <h1 className="mt-1 text-3xl font-bold">{p.plan}</h1>
            <p className="mt-1 text-sm text-[#e0f2fe]">{t("Policy no. {policy_no}", { policy_no: p.policy_no })}</p>
          </div>
          <div className="flex flex-col items-start gap-3 sm:items-end">
            <Badge tone={p.status === "Active" ? "green" : "red"}>{t(p.status)}</Badge>
            <DownloadButton save={() => api.downloadPolicy(p.policy_no)} label={t("Download policy")} className="bg-[#ffffff] text-[#075985] hover:bg-[#e0f2fe]" />
          </div>
        </div>
      </section>

      <Card>
        <CardHeader title={t("Policy schedule")} />
        <CardBody className="space-y-6">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-4 sm:grid-cols-3">
            <Fact label={t("Policy holder")}>{p.holder_name}</Fact>
            <Fact label={t("Date of birth")}>{niceDate(p.dob)}</Fact>
            <Fact label={t("Gender")}>{p.gender === "F" ? t("Female") : p.gender === "M" ? t("Male") : p.gender}</Fact>
            <Fact label={t("Insurer")}>{p.provider_name}</Fact>
            <Fact label={t("Covered since")}>{niceDate(p.inception_date)}</Fact>
            <Fact label={t("Current policy period")}>
              <span className="inline-flex items-center gap-1"><CalendarDays size={14} aria-hidden="true" />{t(" {niceDate} to {niceDate3}", { niceDate: niceDate(p.period_start), niceDate3: niceDate(p.period_end) })}</span>
            </Fact>
            <Fact label={t("Declared pre-existing conditions")}>{p.declared_ped.length ? p.declared_ped.join(", ") : t("None declared")}</Fact>
          </dl>
          <div className="flex items-center gap-4 border-t border-slate-100 pt-5">
            <CoverRing remaining={p.remaining} total={p.sum_insured} />
            <div className="space-y-0.5">
              <p className="tabular text-2xl font-bold text-slate-900">{rupees(p.remaining)}</p>
              <p className="text-sm text-slate-600">{t("cover remaining of {rupees}", { rupees: rupees(p.sum_insured) })}</p>
              <p className="text-xs text-slate-600">{t("{rupees} approved so far · {claims} claim{s}", { rupees: rupees(p.approved_so_far), claims: p.claims, s: p.claims === 1 ? "" : "s" })}</p>
            </div>
          </div>
        </CardBody>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title={<Title icon={Stethoscope}>{t("What this plan covers")}</Title>} />
          <CardBody><ul className="divide-y divide-slate-100">{p.benefits.map((x) => <Term key={x.label} term={x} />)}</ul></CardBody>
        </Card>
        <Card>
          <CardHeader title={<Title icon={Hourglass}>{t("Waiting periods")}</Title>} />
          <CardBody>
            <ul className="divide-y divide-slate-100">{p.waiting_periods.map((x) => <Term key={x.label} term={x} />)}</ul>
            <div className="mt-4 border-t border-slate-100 pt-3">
              <p className="text-sm font-semibold text-slate-900">{t("Not covered at all")}</p>
              <p className="mt-1.5 flex flex-wrap gap-1.5">{p.exclusions.map((x) => <Badge key={x} tone="slate" className="capitalize">{x}</Badge>)}</p>
              <p className="mt-1 text-[11px] text-slate-500">{t("Clause 4.1")}</p>
            </div>
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader title={<Title icon={Building2}>{t("Cashless network hospitals")}</Title>} />
        <CardBody>
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {p.network.map((h) => (
              <li key={h.name} className="rounded-lg border border-slate-200 p-3">
                <p className="text-sm font-semibold text-slate-900">{h.name}</p>
                <p className="text-xs text-slate-600">{h.address}</p>
              </li>
            ))}
          </ul>
        </CardBody>
      </Card>

      <section className="space-y-3" aria-labelledby="claims-on-policy">
        <h2 id="claims-on-policy" className="text-sm font-semibold uppercase tracking-wide text-slate-600">{t("Claims on this policy")}</h2>
        {p.claim_list.length === 0
          ? <Card><CardBody><p className="text-sm text-slate-600">{t("No claims have been raised on this policy yet.")}</p></CardBody></Card>
          : <div className="space-y-3">{p.claim_list.map((c) => <ClaimCard key={c.id} c={c} />)}</div>}
      </section>

      <Card>
        <CardHeader title={<Title icon={FileText}>{t("Policy wording")}</Title>} />
        <CardBody className="space-y-3">
          {sections.map((sec) => (
            <details key={sec} className="rounded-lg border border-slate-200 open:bg-slate-50/50">
              <summary className="min-h-10 cursor-pointer select-none px-4 py-2.5 text-sm font-semibold text-slate-900">{sec}</summary>
              <div className="space-y-3 px-4 pb-4">
                {p.clauses.filter((c) => c.section === sec).map((c) => (
                  <div key={c.clause_id}>
                    <p className="text-xs font-semibold text-slate-700">{c.clause_id} · {tx(c.title)}</p>
                    <p className="text-sm text-slate-700">{c.text}</p>
                  </div>
                ))}
              </div>
            </details>
          ))}
          <p className="text-xs text-slate-500">{t("This is a synthetic demo policy. The wording shown is the version that applies to your plan.")}</p>
        </CardBody>
      </Card>
    </div>
  );
}
