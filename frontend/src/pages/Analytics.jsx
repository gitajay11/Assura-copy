import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AlarmClock, CheckCircle2 } from "lucide-react";
import { api } from "../lib/api";
import { cn, label, minutesText, rupees } from "../lib/utils";
import { Badge, Card, CardBody, CardHeader } from "../components/ui/ui";
import { EmptyState, ErrorBox, Skeleton } from "../components/shared";
import { locale, t } from "../lib/i18n";

const PERIODS = [["30", "Last 30 days"], ["90", "Last 90 days"], ["", "All time"]];
const pctText = (p) => (p == null ? "-" : `${p}%`);

/** One headline number with the sentence that explains it. */
const Figure = ({ title, value, children }) => (
  <Card><CardBody className="space-y-1 p-4 sm:p-5">
    <p className="text-sm font-medium text-slate-600">{title}</p>
    <p className="whitespace-nowrap text-xl font-bold leading-tight text-slate-900 sm:text-3xl">{value}</p>
    <p className="text-xs text-slate-600">{children}</p>
  </CardBody></Card>
);

/** Answers inside the IRDAI limit: a bar out of 100%, and how it was worked out. */
function TimeLimitRow({ x }) {
  const total = x.answered + x.waiting_late;
  const missed = total - x.in_time;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h3 className="font-semibold text-slate-900">{x.kind === "preauth" ? t("Pre-authorization") : t("Discharge")} <span className="text-sm font-normal text-slate-600">· {t("limit {n} h", { n: x.limit_hours })}</span></h3>
        <span className="text-xl font-bold text-slate-900">{pctText(x.in_time_pct)}</span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-slate-200" role="img" aria-label={t("{pct} answered in time", { pct: pctText(x.in_time_pct) })}>
        <div className="h-full rounded-full bg-teal-500" style={{ width: `${x.in_time_pct || 0}%` }} />
      </div>
      {total === 0 ? <p className="text-sm text-slate-600">{t("Nothing answered in this period.")}</p> : (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-slate-700">
          <span>{t("{a} of {b} in time", { a: x.in_time, b: total })}</span>
          <span>{t("usual time {time}", { time: minutesText(x.median_minutes) })}</span>
          {missed === 0 ? <Badge tone="green"><CheckCircle2 size={12} aria-hidden="true" />{t("None late")}</Badge> : <Badge tone="red"><AlarmClock size={12} aria-hidden="true" />{t("{n} late", { n: missed })}</Badge>}
          {x.waiting_late > 0 && <span className="text-slate-600">{t("{n} still waiting", { n: x.waiting_late })}</span>}
        </div>
      )}
    </div>
  );
}

const SERIES = [["received", "Received", "bg-teal-500"], ["answered", "Answered", "bg-amber-600"]];

/** Claims received and answered per week. Hover, tap or focus a week for its numbers; the table below has them all. */
function Weeks({ weeks }) {
  const [at, setAt] = useState(null);
  const top = Math.max(1, ...weeks.flatMap((w) => [w.received, w.answered]));
  const step = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 5000].find((s) => top / s <= 4) || top;
  const max = Math.ceil(top / step) * step;
  const day = (iso) => new Date(iso + "T00:00:00").toLocaleDateString(locale(), { day: "numeric", month: "short" });
  const shown = at == null ? null : weeks[at];
  return (
    <div>
      <div className="mb-3 flex min-h-6 flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-700">
        {SERIES.map(([k, name, bg]) => <span key={k} className="inline-flex items-center gap-1.5"><span className={cn("h-2.5 w-2.5 rounded-sm", bg)} aria-hidden="true" />{t(name)}</span>)}
      </div>
      <div className="flex gap-2">
        <div className="relative h-44 w-6 shrink-0 text-right text-xs text-slate-500" aria-hidden="true">
          {Array.from({ length: Math.round(max / step) + 1 }, (_, i) => <span key={i} className="tabular absolute right-0 translate-y-1/2 leading-none" style={{ bottom: `${(i * step / max) * 100}%` }}>{i * step}</span>)}
        </div>
        <div className="relative min-w-0 flex-1" onMouseLeave={() => setAt(null)}>
          <div className="absolute inset-x-0 top-0 h-44" aria-hidden="true">
            {Array.from({ length: Math.round(max / step) + 1 }, (_, i) => <span key={i} className={cn("absolute inset-x-0 border-t", i ? "border-slate-100" : "border-slate-300")} style={{ bottom: `${(i * step / max) * 100}%` }} />)}
          </div>
          <div className="relative flex">
            {weeks.map((w, i) => (
              <button key={w.week} type="button" onMouseEnter={() => setAt(i)} onFocus={() => setAt(i)} onBlur={() => setAt(null)} onClick={() => setAt(i)}
                aria-label={t("Week of {date}: {a} received, {b} answered", { date: day(w.week), a: w.received, b: w.answered })}
                className={cn("min-w-0 flex-1 rounded-md transition-colors", at === i && "bg-slate-100/70")}>
                <span className="flex h-44 items-end justify-center gap-0.5">
                  {SERIES.map(([k, , bg]) => <span key={k} className={cn("w-[34%] max-w-5 rounded-t", bg)} style={{ height: `${(w[k] / max) * 100}%` }} />)}
                </span>
                <span className={cn("block truncate pt-1.5 text-xs text-slate-600", i % 2 !== (weeks.length - 1) % 2 && "max-sm:invisible")}>{day(w.week)}</span>
              </button>
            ))}
          </div>
          {shown && (
            <div role="status" className={cn("pointer-events-none absolute top-0 z-10 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-lg", at >= weeks.length / 2 ? "-translate-x-full" : "")}
              style={{ left: `${((at + (at >= weeks.length / 2 ? 0 : 1)) / weeks.length) * 100}%` }}>
              <p className="whitespace-nowrap font-semibold text-slate-900">{t("Week of {date}", { date: day(shown.week) })}</p>
              {SERIES.map(([k, name]) => <p key={k} className="flex justify-between gap-4 text-slate-700"><span>{t(name)}</span><b className="tabular">{shown[k]}</b></p>)}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/** Ranked amounts or counts: one colour, the number written beside each bar. */
function Bars({ rows, format }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r.name}>
          <div className="flex items-baseline justify-between gap-3 text-sm"><span className="min-w-0 text-slate-700">{r.name}</span><b className="tabular shrink-0 text-slate-900">{format(r.value)}</b></div>
          <div className="mt-1 h-2"><div className="h-full rounded-r bg-teal-500" style={{ width: `${Math.max(1, (r.value / max) * 100)}%` }} /></div>
        </li>
      ))}
    </ul>
  );
}

const None = ({ children }) => <p className="py-4 text-sm text-slate-600">{children}</p>;

/** How this insurer is doing: speed against the IRDAI limits, money, agreement with the AI, and why claims are cut or rejected. */
export default function Analytics() {
  const [params, setParams] = useSearchParams();
  const days = PERIODS.some(([k]) => k === params.get("days")) ? params.get("days") : "";
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    let on = true;
    setError(null);
    api.insurerAnalytics(days).then((x) => on && setD(x)).catch((e) => on && setError(e));
    return () => { on = false; };
  }, [days]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{t("Analytics")}</h1>
          <p className="text-sm text-slate-600">{t("Worked out from your claims and their audit log. Counts claims received in the period.")}</p>
        </div>
        <div role="group" aria-label={t("Period")} className="flex gap-1 rounded-xl border border-slate-200 bg-white p-1">
          {PERIODS.map(([k, name]) => (
            <button key={k} type="button" aria-pressed={days === k} onClick={() => setParams(k ? { days: k } : {}, { replace: true })}
              className={cn("min-h-10 rounded-lg px-3 text-sm font-medium transition", days === k ? "bg-teal-600 text-white" : "text-slate-700 hover:bg-slate-100")}>{t(name)}</button>
          ))}
        </div>
      </div>
      <ErrorBox error={error} />
      {!d ? (!error && <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>)
        : d.claims === 0 ? <Card><EmptyState title={t("No claims in this period")} text={t("Choose a longer period to see the numbers.")} /></Card> : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
            <Figure title={t("Claims received")} value={d.claims}>{t("{a} approved, {r} rejected, {w} waiting for a decision", { a: d.approved, r: d.rejected, w: d.waiting })}</Figure>
            <Figure title={t("Approved to pay")} value={rupees(d.money.payable)}>{t("of {amt} billed on {n} discharge claims", { amt: rupees(d.money.claimed), n: d.money.claims })}</Figure>
            <Figure title={t("Not covered by policy")} value={rupees(d.money.not_covered)}>{t("found by the policy rules and removed before payment")}</Figure>
            <Figure title={t("Reviewer agreed with the AI")} value={pctText(d.ai.agreed_pct)}>{t("{a} of {b} decisions", { a: d.ai.agreed, b: d.ai.decisions })}</Figure>
          </div>

          <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader title={t("Answered within the IRDAI limit")} />
              <CardBody className="space-y-6">
                {d.time_limits.map((x) => <TimeLimitRow key={x.kind} x={x} />)}
                <p className="text-xs text-slate-600">{t("Time runs from the hospital's last upload to the reviewer's answer. Appeals are not counted.")}</p>
              </CardBody>
            </Card>
            <Card>
              <CardHeader title={t("Claims per week")} />
              <CardBody><Weeks weeks={d.weeks} /></CardBody>
            </Card>
            <Card>
              <CardHeader title={t("Why amounts were not covered")} />
              <CardBody>{d.deductions.length ? <Bars rows={d.deductions.map((x) => ({ name: label(x.reason), value: x.amount }))} format={rupees} /> : <None>{t("No deductions in this period.")}</None>}</CardBody>
            </Card>
            <Card>
              <CardHeader title={t("Why claims were rejected")} />
              <CardBody className="space-y-4">
                {d.rejections.length ? <Bars rows={d.rejections.map((x) => ({ name: t(x.reason), value: x.claims }))} format={(n) => n} /> : <None>{t("No rejections in this period.")}</None>}
                <p className="border-t border-slate-100 pt-3 text-sm text-slate-700">{t("Appeals: {n} raised, {a} accepted, {o} open", { n: d.appeals.raised, a: d.appeals.accepted, o: d.appeals.open })}</p>
              </CardBody>
            </Card>
          </div>

          <Card>
            <CardHeader title={t("By hospital")} />
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="text-left text-xs text-slate-600"><th className="px-5 py-2.5 font-medium">{t("Hospital")}</th><th className="px-3 py-2.5 text-right font-medium">{t("Claims")}</th><th className="px-3 py-2.5 text-right font-medium">{t("Billed")}</th><th className="px-5 py-2.5 text-right font-medium">{t("Approved to pay")}</th></tr></thead>
                <tbody className="divide-y divide-slate-100 border-t border-slate-100">
                  {d.hospitals.map((h) => <tr key={h.name}><td className="px-5 py-3 text-slate-900">{h.name}</td><td className="px-3 py-3 text-right">{h.claims}</td><td className="whitespace-nowrap px-3 py-3 text-right">{rupees(h.claimed)}</td><td className="whitespace-nowrap px-5 py-3 text-right">{rupees(h.payable)}</td></tr>)}
                </tbody>
              </table>
            </div>
            <p className="px-5 pb-4 pt-2 text-xs text-slate-600">{t("Billed and approved amounts count approved discharge claims only.")}</p>
          </Card>
        </>
      )}
    </div>
  );
}
