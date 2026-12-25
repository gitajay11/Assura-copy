import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Building2, CheckCircle2, X } from "lucide-react";
import { api } from "../../lib/api";
import { rupees } from "../../lib/utils";
import { Button } from "../../components/ui/ui";
import { ErrorBox, Loading } from "../../components/shared";
import DownloadButton from "../../components/DownloadButton";
import { t } from "../../lib/i18n";

const Block = ({ title, children }) => (
  <section className="space-y-2"><h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">{title}</h3>{children}</section>
);

/** Everything about a plan before buying it, in a dialog: benefits, waiting periods, exclusions, the policy wording and the network. */
export default function PlanDetails({ plan, premium, age, chosen, onClose, onChoose }) {
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  const closeRef = useRef(null);

  useEffect(() => { api.patientPlanDetails(plan.plan).then(setD).catch(setError); }, [plan.plan]);
  useEffect(() => {
    const prev = document.activeElement, overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";                         // the page behind does not scroll
    closeRef.current?.focus();
    const key = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("keydown", key); document.body.style.overflow = overflow; prev?.focus?.(); };
  }, [onClose]);

  // a portal: the page content has an animated transform, which would otherwise pin the overlay inside it
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/75 p-0 backdrop-blur-sm sm:items-center sm:p-6" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-labelledby="pd-title" className="fade-up flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-t-2xl bg-white shadow-2xl sm:rounded-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 p-5">
          <div className="min-w-0 flex-1 space-y-1">
            <h2 id="pd-title" className="text-xl font-semibold">{plan.plan}</h2>
            <p className="text-sm text-slate-600">{plan.tagline} · {rupees(plan.sum_insured)} {t("cover")} · <strong>{rupees(premium)}</strong> {t("per year")}</p>
            <div className="pt-2"><DownloadButton save={() => api.downloadPlanBrochure(plan.plan, age)} label={t("Download brochure")} className="border border-teal-600/40 text-teal-700 hover:bg-teal-50" /></div>
          </div>
          <button ref={closeRef} onClick={onClose} aria-label={t("Close")} className="rounded-lg p-2 text-slate-600 hover:bg-slate-100"><X size={18} aria-hidden="true" /></button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-5">
          {error && <ErrorBox error={error} />}
          {!d && !error && <Loading />}
          {d && <>
            <Block title={t("What the plan covers")}>
              <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">{d.benefits.map((b) => (
                <div key={b.label} className="rounded-xl border border-slate-200 p-3">
                  <dt className="text-xs text-slate-600">{b.label}</dt>
                  <dd className="font-semibold">{b.value}</dd>
                  <p className="mt-0.5 text-xs text-slate-600">{b.detail} <span className="text-slate-500">[{t("clause")} {b.clause_id}]</span></p>
                </div>))}</dl>
            </Block>
            <Block title={t("Waiting periods")}>
              <ul className="space-y-2">{d.waiting_periods.map((w) => (
                <li key={w.label} className="flex items-start justify-between gap-3 rounded-xl border border-slate-200 p-3 text-sm">
                  <span><strong>{w.label}</strong><br /><span className="text-xs text-slate-600">{w.detail}</span></span>
                  <span className="shrink-0 font-semibold">{w.value}</span>
                </li>))}</ul>
            </Block>
            <Block title={t("Not covered")}>
              <div className="flex flex-wrap gap-2">{d.exclusions.map((x) => <span key={x} className="rounded-full bg-slate-100 px-3 py-1 text-xs capitalize text-slate-700">{x.replace(/_/g, " ")}</span>)}</div>
            </Block>
            <Block title={t("Policy wording")}>
              <div className="space-y-2">{d.clauses.map((c) => (
                <details key={c.clause_id} className="group rounded-xl border border-slate-200 p-3 text-sm open:bg-slate-50">
                  <summary className="cursor-pointer font-medium">{c.clause_id} · {c.title} <span className="text-xs font-normal text-slate-500">({c.section})</span></summary>
                  <p className="mt-2 text-slate-700">{c.text}</p>
                </details>))}</div>
            </Block>
            <Block title={`${t("Cashless hospitals")} (${d.network.length})`}>
              <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">{d.network.map((h) => (
                <li key={h.name} className="flex items-start gap-2 rounded-xl border border-slate-200 p-3 text-sm"><Building2 size={15} className="mt-0.5 shrink-0 text-teal-700" aria-hidden="true" /><span><strong>{h.name}</strong><br /><span className="text-xs text-slate-600">{h.address}</span></span></li>))}</ul>
            </Block>
          </>}
        </div>

        <div className="flex items-center justify-between gap-3 border-t border-slate-200 p-4">
          <button onClick={onClose} className="rounded-lg px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">{t("Back")}</button>
          <Button onClick={() => { onChoose(plan.plan); onClose(); }}>{chosen ? <><CheckCircle2 size={16} aria-hidden="true" /> {t("Selected")}</> : t("Choose this plan")}</Button>
        </div>
      </div>
    </div>,
    document.body
  );
}
