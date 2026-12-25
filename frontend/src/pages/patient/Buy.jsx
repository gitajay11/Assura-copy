import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BackLink } from "../../components/GlassNav";
import { AlertTriangle, CheckCircle2, ShieldCheck } from "lucide-react";
import PlanDetails from "./PlanDetails";
import DatePicker, { yearsAgoIso } from "../../components/DatePicker";
import { api } from "../../lib/api";
import { cn, rupees } from "../../lib/utils";
import { Button, Card, CardBody } from "../../components/ui/ui";
import { ErrorBox, Loading } from "../../components/shared";
import { niceDate } from "./Dashboard";
import { t } from "../../lib/i18n";

const GENDER = { F: "Female", M: "Male", O: "Other" };

const sel = (on) => cn("rounded-xl border p-4 text-left transition focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-sky-600",
  on ? "border-teal-600 bg-teal-50/70 ring-2 ring-teal-600/30" : "border-slate-300 bg-white/70 hover:border-slate-400");

/** Buy a policy: pick an insurer and a plan, give a few details, confirm. Demo only: no payment is taken. */
export default function Buy() {
  const [cat, setCat] = useState(null);
  const [error, setError] = useState(null);
  const [f, setF] = useState({ provider: "", plan: "", dob: "", gender: "", declared_ped: [], accept_terms: false, confirm_dob: false });
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);
  const [tried, setTried] = useState(false);
  const [view, setView] = useState(null);          // the plan whose full details are open

  useEffect(() => { api.patientPlans(f.dob).then(setCat).catch(setError); }, [f.dob]);   // the premium depends on age
  if (!cat && !error) return <Loading />;
  if (!cat) return <ErrorBox error={error} retry />;

  const set = (k, v) => { setF((x) => ({ ...x, [k]: v, ...(k === "dob" ? { confirm_dob: false } : {}) })); setError(null); };
  // the buyer covers themselves, so the details should match their earlier policies (the server checks this too)
  const { dobs = [], genders = [] } = cat.earlier || {};
  const otherDob = !!f.dob && dobs.length > 0 && !dobs.includes(f.dob);
  const otherGender = !!f.gender && genders.length > 0 && !genders.includes(f.gender);
  const plan = cat.plans.find((p) => p.plan === f.plan);
  const missing = !f.provider ? t("Choose an insurance provider") : !f.plan ? t("Choose a plan") : !f.dob ? t("Enter your date of birth")
    : otherDob && !f.confirm_dob ? t("Check the date of birth: it is different from your earlier policy")
    : !f.gender ? t("Choose a gender") : otherGender ? t("The gender does not match your earlier policy") : !f.accept_terms ? t("Please accept the terms to continue") : "";

  const buy = async (e) => {
    e.preventDefault();
    setTried(true);
    if (missing) { document.getElementById("buy-missing")?.scrollIntoView({ behavior: "smooth", block: "center" }); return; }
    setBusy(true); setError(null);
    try { setDone(await api.patientBuyPolicy(f)); } catch (err) { setError(err); setBusy(false); }
  };

  if (done) return (
    <div className="mx-auto max-w-xl space-y-5 py-6 text-center">
      <CheckCircle2 size={44} className="mx-auto text-emerald-600" aria-hidden="true" />
      <h1 className="text-2xl font-semibold">{t("Your policy is active")}</h1>
      <Card><CardBody className="space-y-1 text-left text-sm">
        <p><span className="text-slate-600">{t("Policy number")}: </span><strong>{done.policy_no}</strong></p>
        <p><span className="text-slate-600">{t("Plan")}: </span><strong>{done.policy.plan}</strong> · {done.policy.provider_name}</p>
        <p><span className="text-slate-600">{t("Valid")}: </span><strong>{done.policy.period_start} → {done.policy.period_end}</strong></p>
        <p><span className="text-slate-600">{t("Yearly premium")}: </span><strong>{rupees(done.premium)}</strong> <span className="text-xs text-slate-500">{t("(demo: nothing was charged)")}</span></p>
      </CardBody></Card>
      <div className="flex justify-center gap-3">
        <Link to={`/patient/policies/${done.policy_no}`} className="inline-flex h-11 items-center rounded-lg bg-teal-700 px-5 text-sm font-semibold text-white hover:bg-teal-800">{t("View policy details ")}</Link>
        <Link to="/patient" className="inline-flex h-11 items-center rounded-lg border border-slate-300 bg-white/70 px-5 text-sm font-semibold hover:bg-white">{t("My dashboard")}</Link>
      </div>
    </div>
  );

  return (
    <form onSubmit={buy} noValidate className="grid items-start gap-x-8 gap-y-6 pb-20 lg:pb-0 lg:grid-cols-[minmax(0,1fr)_23rem]">
      <div className="space-y-3 lg:col-span-2">
        <BackLink to="/patient">{t(" My dashboard")}</BackLink>
        <h1 className="text-2xl font-semibold">{t("Buy a policy")}</h1>
        <p className="text-sm text-slate-600">{t("Choose a plan and tell us a little about the person being covered. This is a demo: no payment is taken.")}</p>
      </div>

      <div className="min-w-0 space-y-6">
      <section className="space-y-3" aria-labelledby="b1"><h2 id="b1" className="text-sm font-semibold uppercase tracking-wide text-slate-600">1. {t("Insurance provider")}</h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" role="radiogroup" aria-labelledby="b1">
          {cat.providers.map((p) => (
            <button type="button" role="radio" aria-checked={f.provider === p.id} key={p.id} onClick={() => set("provider", p.id)} className={sel(f.provider === p.id)}>
              <span className="font-semibold">{p.name}</span>
            </button>))}
        </div>
      </section>

      <section className="space-y-3" aria-labelledby="b2"><h2 id="b2" className="text-sm font-semibold uppercase tracking-wide text-slate-600">2. {t("Plan")}</h2>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3" role="radiogroup" aria-labelledby="b2">
          {cat.plans.map((p) => (
            <div key={p.plan} className={cn(sel(f.plan === p.plan), "flex flex-col gap-2 p-0")}>
              <button type="button" role="radio" aria-checked={f.plan === p.plan} onClick={() => set("plan", p.plan)} className="flex-1 space-y-2 rounded-t-xl p-4 text-left focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-sky-600">
                <span className="flex items-center gap-2 font-semibold"><ShieldCheck size={16} className="text-teal-700" aria-hidden="true" />{p.plan.replace("Assura Shield ", "")}{f.plan === p.plan && <CheckCircle2 size={15} className="ml-auto text-teal-700" aria-label={t("Selected")} />}</span>
                <span className="block text-xs text-slate-600">{p.tagline}</span>
                <span className="block text-xl font-bold tabular">{rupees(p.sum_insured)} <span className="text-xs font-normal text-slate-600">{t("cover")}</span></span>
                <span className="block text-sm"><strong className="tabular">{rupees(p.premium ?? p.base_premium)}</strong> <span className="text-slate-600">{t("per year")}{p.premium == null ? t(" (from)") : ""}</span></span>
                <ul className="space-y-1 pt-1 text-xs text-slate-700">{p.highlights.map((h) => <li key={h}>• {h}</li>)}</ul>
              </button>
              <button type="button" onClick={() => setView(p)} className="mx-4 mb-4 rounded-lg border border-teal-600/40 px-3 py-2 text-sm font-semibold text-teal-700 transition hover:bg-teal-50">{t("View full details")}</button>
            </div>))}
        </div>
      </section>

      <section className="space-y-3" aria-labelledby="b3"><h2 id="b3" className="text-sm font-semibold uppercase tracking-wide text-slate-600">3. {t("About the person covered")}</h2>
        <Card><CardBody className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div><label htmlFor="b-dob" className="mb-1.5 block text-sm font-medium">{t("Date of birth")}</label>
              <DatePicker id="b-dob" label={t("Date of birth")} placeholder={t("Select date of birth")} value={f.dob} min={yearsAgoIso(cat.max_age + 1)} max={yearsAgoIso(cat.min_age)} onChange={(v) => set("dob", v)} clearable={false} />
              <p className="mt-1 text-xs text-slate-500">{t("Age {min} to {max}. The premium depends on age.", { min: cat.min_age, max: cat.max_age })}</p></div>
            <div role="group" aria-labelledby="b-g"><span id="b-g" className="mb-1.5 block text-sm font-medium">{t("Gender")}</span>
              <div className="grid grid-cols-3 gap-2">{[["F", "Female"], ["M", "Male"], ["O", "Other"]].map(([v, l]) => (
                <button type="button" key={v} aria-pressed={f.gender === v} onClick={() => set("gender", v)}
                  className={cn("h-11 rounded-lg border text-sm font-medium transition", f.gender === v ? "border-teal-600 bg-teal-50/70 text-teal-800 ring-2 ring-teal-600/30" : "border-slate-300 bg-white/70 hover:border-teal-500")}>{t(l)}</button>))}</div>
              {otherGender && <p role="alert" className="mt-2 flex items-start gap-1.5 text-sm text-red-700"><AlertTriangle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
                <span>{t("Your earlier policy says {gender}. Please choose the same gender to continue.", { gender: t(GENDER[genders[0]]) })}</span></p>}</div>
          </div>
          {otherDob && (
            <div role="alert" className="space-y-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
              <p className="flex items-start gap-2"><AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
                <span><strong>{t("This date of birth is different. Is it correct?")}</strong><br />{t("Your earlier policy has {old}, and you have now entered {now}.", { old: niceDate(dobs[0]), now: niceDate(f.dob) })}</span></p>
              {f.confirm_dob
                ? <p className="flex items-center gap-1.5 font-semibold"><CheckCircle2 size={16} aria-hidden="true" />{t("You confirmed that {now} is correct.", { now: niceDate(f.dob) })}</p>
                : <div className="flex flex-wrap gap-2">
                    <Button type="button" onClick={() => set("confirm_dob", true)}>{t("Yes, it is correct")}</Button>
                    <Button type="button" variant="outline" onClick={() => set("dob", dobs[0])}>{t("No, use {old}", { old: niceDate(dobs[0]) })}</Button>
                  </div>}
            </div>)}
          <fieldset><legend className="mb-1.5 text-sm font-medium">{t("Pre-existing conditions (tick any that apply)")}</legend>
            <div className="flex flex-wrap gap-3">{cat.ped_choices.map((c) => (
              <label key={c} className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-300 bg-white/70 px-3 text-sm">
                <input type="checkbox" checked={f.declared_ped.includes(c)} onChange={(e) => set("declared_ped", e.target.checked ? [...f.declared_ped, c] : f.declared_ped.filter((x) => x !== c))} />{c}</label>))}</div>
            <p className="mt-1 text-xs text-slate-500">{t("Be honest: conditions you do not declare can lead to a claim being declined.")}</p></fieldset>
        </CardBody></Card>
      </section>
      </div>

      <aside className="space-y-4 lg:sticky lg:top-28" aria-label={t("Your selection")}>
        <Card><CardBody className="space-y-3 text-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-600">{t("Your selection")}</h2>
          <dl className="space-y-1.5">
            <div className="flex justify-between gap-3"><dt className="text-slate-600">{t("Provider")}</dt><dd className="text-right font-medium">{cat.providers.find((p) => p.id === f.provider)?.name || "-"}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-slate-600">{t("Plan")}</dt><dd className="text-right font-medium">{plan ? plan.plan.replace("Assura Shield ", "") : "-"}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-slate-600">{t("Cover")}</dt><dd className="text-right font-medium tabular">{plan ? rupees(plan.sum_insured) : "-"}</dd></div>
            <div className="flex justify-between gap-3 border-t border-slate-200 pt-2"><dt className="text-slate-600">{t("Yearly premium")}</dt><dd className="text-right text-lg font-bold tabular">{plan ? rupees(plan.premium ?? plan.base_premium) : "-"}</dd></div>
          </dl>
          {plan && plan.premium == null && <p className="text-xs text-slate-500">{t("Enter your date of birth to see your exact premium.")}</p>}
          <label className="flex items-start gap-2 border-t border-slate-200 pt-3 text-sm"><input type="checkbox" className="mt-1" checked={f.accept_terms} onChange={(e) => set("accept_terms", e.target.checked)} />
            <span>{t("I confirm the details are correct and accept the policy terms. The policy starts today for one year.")}</span></label>
          <div id="buy-missing">{tried && missing && <p role="alert" className="text-sm text-red-700">{missing}</p>}</div>
          <ErrorBox error={error} />
          <Button size="lg" className="w-full" loading={busy}>{busy ? t("Buying...") : plan ? `${t("Buy")} ${plan.plan.replace("Assura Shield ", "")} · ${rupees(plan.premium ?? plan.base_premium)}` : t("Buy policy")}</Button>
        </CardBody></Card>
      </aside>
      {/* phones and tablets: the price and the Buy button stay in view */}
      <div className="fixed inset-x-3 bottom-[calc(5.75rem+env(safe-area-inset-bottom))] z-20 flex items-center gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-2.5 shadow-lg sm:inset-x-0 sm:bottom-0 sm:rounded-none sm:border-x-0 sm:border-b-0 sm:shadow-none lg:hidden">
        <div className="min-w-0 flex-1">
          <p className="truncate text-xs text-slate-600">{plan ? plan.plan.replace("Assura Shield ", "") : t("Choose a plan")}</p>
          <p className="tabular font-bold">{plan ? rupees(plan.premium ?? plan.base_premium) : "-"} <span className="text-xs font-normal text-slate-600">{t("per year")}</span></p>
        </div>
        <Button loading={busy}>{t("Buy policy")}</Button>
      </div>
      {view && <PlanDetails plan={view} age={view.age} premium={view.premium ?? view.base_premium} chosen={f.plan === view.plan} onClose={() => setView(null)} onChoose={(name) => set("plan", name)} />}
    </form>
  );
}
