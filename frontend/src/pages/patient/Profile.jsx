import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "../../lib/api";
import { cn } from "../../lib/utils";
import { ErrorBox, Loading } from "../../components/shared";
import { ClaimList, PolicyCard } from "./Dashboard";
import { t } from "../../lib/i18n";

/** Who is signed in, with their policies and claims one tab apart, so neither is buried under the other. */
export default function PatientProfile() {
  const [me, setMe] = useState(null);
  const [claims, setClaims] = useState(null);
  const [filter, setFilter] = useState("all");
  const [error, setError] = useState(null);
  const [params, setParams] = useSearchParams();
  const view = params.get("view") === "claims" ? "claims" : "policies";   // in the address, so Back returns to the same tab

  useEffect(() => {
    api.patientMe().then(setMe).catch(setError);
    api.patientMyClaims().then(setClaims).catch(setError);
  }, []);

  if (!me || !claims) return error ? <ErrorBox error={error} retry /> : <Loading />;
  const tabs = [["policies", t("My policies"), me.policies.length], ["claims", t("My claims"), claims.length]];

  return (
    <div className="space-y-5">
      <section className="flex items-center gap-4 rounded-3xl bg-gradient-to-br from-[#0c4a6e] via-[#075985] to-[#0369a1] p-5 text-white shadow-xl shadow-sky-900/15 sm:p-6">
        <span aria-hidden="true" className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-white/20 text-2xl font-bold ring-1 ring-inset ring-white/40">{me.name.trim().charAt(0).toUpperCase()}</span>
        <div className="min-w-0">
          <h1 className="truncate text-2xl font-bold sm:text-3xl">{me.name}</h1>
          <p className="mt-0.5 break-words text-sm text-[#e0f2fe]">{t("Signed in as {email} · mobile {mobile}", { email: me.email, mobile: me.mobile })}</p>
        </div>
      </section>
      <ErrorBox error={error} />

      <div role="group" aria-label={t("Profile")} className="flex gap-1.5 rounded-2xl border border-white/60 bg-white/50 p-1.5 backdrop-blur-md sm:w-fit">
        {tabs.map(([k, label, n]) => (
          <button key={k} type="button" aria-pressed={view === k} onClick={() => setParams({ view: k }, { replace: true })}
            className={cn("min-h-11 flex-1 rounded-xl px-5 text-sm font-semibold transition sm:flex-none", view === k ? "bg-teal-600 text-white shadow-sm" : "text-slate-700 hover:bg-white/70")}>
            {label} <span className={cn("ml-1 rounded-full px-1.5 text-xs tabular", view === k ? "bg-white/25" : "bg-slate-200/70")}>{n}</span>
          </button>
        ))}
      </div>

      {view === "claims" ? <ClaimList claims={claims} tab={filter} setTab={setFilter} /> : (
        <section className="space-y-3" aria-label={t("My policies")}>
          <Link to="/patient/buy" className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-teal-700 px-4 text-sm font-semibold text-white hover:bg-teal-800"><Plus size={16} aria-hidden="true" />{t("Buy a policy")}</Link>
          {me.policies.length === 0
            ? <p className="rounded-2xl border border-dashed border-slate-300 bg-white/60 p-8 text-center text-sm text-slate-600">{t("Buy a policy to get covered. It appears here, with its claims, as soon as you buy it.")}</p>
            : <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">{me.policies.map((p) => <PolicyCard key={p.policy_no} p={p} />)}</div>}
        </section>
      )}
    </div>
  );
}
