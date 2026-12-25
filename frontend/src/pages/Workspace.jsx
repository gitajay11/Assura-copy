import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, ChevronDown, ChevronUp, ExternalLink, FileText, Keyboard, Search, X, Maximize2 } from "lucide-react";
import { api } from "../lib/api";
import { cn, codeName, isPre, kindLabel, label, rupees, stageStamps, timeAgo } from "../lib/utils";
import { Badge, Button, Card } from "../components/ui/ui";
import { ConfChip, ErrorBox, Meter, RecBadge, Skeleton, StateBadge, TimeLimit, Timeline } from "../components/shared";
import { AppealPanel, Audit, Breakdown, Extracted, Flags, HospitalPanel, Recommendation, ReviewerPanel, Rules } from "./ClaimDetail";
import { t, tx } from "../lib/i18n";
import DocumentViewer from "../components/DocumentViewer";

const HIGH = 0.4;
const byPriority = (a, b) =>
  (b.state === "REVIEWER_QUEUE") - (a.state === "REVIEWER_QUEUE") ||
  (a.state === "REVIEWER_QUEUE" ? b.risk_score - a.risk_score : new Date(b.updated_at) - new Date(a.updated_at));
const riskTone = (r) => (r > HIGH ? "text-red-700 bg-red-50 ring-red-200" : r >= 0.2 ? "text-amber-800 bg-amber-50 ring-amber-300" : "text-emerald-800 bg-emerald-50 ring-emerald-200");

/** Small accessible tab strip. */
function Tabs({ tabs, value, onChange, className }) {
  return (
    <div role="tablist" className={cn("flex gap-1 overflow-x-auto", className)}>
      {tabs.map((tb) => (
        <button key={tb.id} role="tab" id={`tab-${tb.id}`} aria-selected={value === tb.id} aria-controls={`panel-${tb.id}`} onClick={() => onChange(tb.id)}
          className={cn("flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition",
            value === tb.id ? "bg-teal-600 text-white shadow-sm" : "text-slate-600 hover:bg-slate-100")}>
          {t(tb.label)}
          {tb.count != null && <span className={cn("rounded-full px-1.5 text-xs", value === tb.id ? "bg-white/25" : "bg-slate-200 text-slate-700")}>{tb.count}</span>}
        </button>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ left: the queue
function QueueRail({ list, activeId, q, setQ, pendingOnly, setPendingOnly, pendingCount }) {
  return (
    <aside aria-label={t("Claims queue")} className="hidden min-h-0 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white xl:flex">
      <div className="space-y-2 border-b border-slate-100 p-3">
        <div className="relative">
          <Search size={15} className="absolute left-3 top-3 text-slate-500" aria-hidden="true" />
          <input value={q} onChange={(e) => setQ(e.target.value)} aria-label={t("Search the queue")} placeholder={t("Search claims")}
            className="h-10 w-full rounded-lg border border-slate-300 pl-9 pr-3 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100" />
        </div>
        <div className="grid grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1 text-xs font-medium">
          {[[true, t("To decide ({n})", { n: pendingCount })], [false, t("All claims")]].map(([v, lbl]) => (
            <button key={String(v)} onClick={() => setPendingOnly(v)} aria-pressed={pendingOnly === v}
              className={cn("rounded-md py-1.5 transition", pendingOnly === v ? "bg-white text-teal-700 shadow-sm" : "text-slate-600 hover:text-slate-900")}>{lbl}</button>
          ))}
        </div>
      </div>
      <ul className="min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto">
        {list === null && [0, 1, 2, 3].map((i) => <li key={i} className="p-3"><Skeleton className="h-12" /></li>)}
        {list?.length === 0 && <li className="p-6 text-center text-sm text-slate-600">{t("Nothing here. ")}{pendingOnly ? t("Your queue is clear.") : t("No claims match.")}</li>}
        {list?.map((c) => (
          <li key={c.id}>
            <Link to={`/claims/${c.id}`} aria-current={c.id === activeId ? "true" : undefined}
              className={cn("block px-3 py-3 transition hover:bg-slate-50", c.id === activeId && "bg-teal-50 shadow-[inset_3px_0_0_#0369a1]")}>
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-sm font-semibold text-slate-900">{c.patient || t("Unknown patient")}</span>
                <span className={cn("shrink-0 rounded-full px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset", riskTone(c.risk_score))} title={t("Risk score")}>
                  {Math.round(c.risk_score * 100)}%
                </span>
              </div>
              <div className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-600">
                <span className="font-medium">#{c.id}</span>
                {isPre(c) && <span className="rounded bg-sky-100 px-1 font-medium text-sky-800">{t("Pre-auth")}</span>}
                {c.appeal === "open" && <span className="rounded bg-sky-100 px-1 font-medium text-sky-800">{t("Appeal")}</span>}
                <span className="truncate">{c.hospital}</span>
              </div>
              <div className="mt-1.5 flex items-center justify-between gap-2">
                {c.state === "REVIEWER_QUEUE" ? <RecBadge rec={c.recommendation} /> : <StateBadge state={c.state} />}
                <span className="text-xs text-slate-500">{timeAgo(c.updated_at)}</span>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </aside>
  );
}

// ------------------------------------------------------------------ centre: the documents
function DocViewer({ cid, doc }) {
  const [src, setSrc] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    let live = true, url = null;
    setSrc(null); setErr(null);
    api.insurerDocumentBlob(cid, doc.id)
      .then((r) => { if (!live) return URL.revokeObjectURL(r.url); url = r.url; setSrc(r); })
      .catch((e) => live && setErr(e));
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [cid, doc.id]);
  if (err) return <div className="p-4"><ErrorBox error={err} /></div>;
  if (!src) return <div className="p-4"><Skeleton className="h-[55vh]" /></div>;
  return src.type.startsWith("image/")
    ? <div className="h-full overflow-auto bg-slate-100 p-3"><img src={src.url} alt={t("{label} uploaded by the hospital", { label: label(doc.type) })} className="mx-auto max-w-full rounded shadow" /></div>
    : <iframe title={t("{label} document", { label: label(doc.type) })} src={src.url} className="h-full w-full bg-white" />;
}

/** The bill as structured lines. Lines the rules disallowed are tinted; picking a rule brightens its own lines and scrolls to them. */
function BillView({ d, focus }) {
  const bill = d.documents.find((x) => x.type === "bill")?.extracted;
  const lines = bill?.bill_lines || [];
  const hit = {};
  (d.evaluation?.decision?.breakdown?.disallowed || []).forEach((x) => (hit[x.item] = x));
  const active = (l) => focus?.clause != null && hit[l.description] && String(hit[l.description].clause_id) === String(focus.clause);
  const matched = lines.filter(active).length;
  const total = lines.reduce((s, l) => s + (l.amount || 0), 0);
  const root = useRef();

  useEffect(() => {
    if (!focus) return;
    const el = root.current?.querySelector("[data-active='true']");
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el?.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
  }, [focus]);

  if (!lines.length) return <p className="p-6 text-sm text-slate-600">{t("No itemised bill was read for this claim.")}</p>;
  return (
    <div ref={root} className="h-full overflow-auto">
      <table className="w-full text-left text-sm">
        <thead className="sticky top-0 bg-slate-50 text-xs uppercase tracking-wide text-slate-600">
          <tr><th className="px-4 py-2">{t("Bill line")}</th><th className="max-sm:hidden">{t("Category")}</th><th className="text-right">{t("Qty")}</th><th className="px-4 text-right">{t("Amount")}</th></tr>
        </thead>
        <tbody>
          {lines.map((l, i) => (
            <tr key={i} data-active={active(l) || undefined}
              className={cn("border-t border-slate-100 transition-colors", active(l) ? "bg-amber-100 font-medium" : hit[l.description] && "bg-red-50/70")}>
              <td className="px-4 py-2">
                {l.description}
                {hit[l.description] && <Badge tone="red" className="ml-2">{t("cl. {clause_id}", { clause_id: hit[l.description].clause_id })}</Badge>}
              </td>
              <td className="text-slate-600 max-sm:hidden">{label(l.category)}</td>
              <td className="text-right">{l.qty}</td>
              <td className="px-4 text-right tabular">{rupees(l.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot><tr className="border-t-2 border-slate-200 font-semibold"><td className="px-4 py-2" colSpan={2}>{t("Total of lines")}</td><td className="max-sm:hidden" /><td className="px-4 text-right tabular">{rupees(total)}</td></tr></tfoot>
      </table>
      {focus && matched === 0 && <p className="m-4 rounded-lg bg-slate-100 p-3 text-sm text-slate-700">{t("This rule is not tied to a single bill line. Its evidence is quoted above.")}</p>}
    </div>
  );
}

function Viewer({ d, focus, clearFocus }) {
  const docs = d.documents || [];
  const hasBill = !!d.documents.find((x) => x.type === "bill")?.extracted?.bill_lines?.length;
  const tabs = useMemo(() => [
    ...(hasBill ? [{ id: "bill", label: "Bill lines" }] : []),
    ...docs.map((x) => ({ id: `doc-${x.id}`, label: label(x.type) })),
  ], [docs, hasBill]);
  const [tab, setTab] = useState(tabs[0]?.id);
  useEffect(() => { if (!tabs.some((t) => t.id === tab)) setTab(tabs[0]?.id); }, [tabs, tab]);
  useEffect(() => { if (focus && hasBill) setTab("bill"); }, [focus, hasBill]);   // "Show on bill" jumps to the lines
  const cur = docs.find((x) => `doc-${x.id}` === tab);
  const [viewing, setViewing] = useState(null);

  return (
    <section id="documents" aria-label={t("Documents")} className="scroll-mt-20 flex min-h-[26rem] min-w-0 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white">
      <div className="flex items-center gap-2 border-b border-slate-100 p-2">
        <Tabs tabs={tabs} value={tab} onChange={setTab} className="min-w-0 flex-1" />
        {cur && (
          <button onClick={() => setViewing(cur)}
            className="inline-flex shrink-0 items-center gap-1 rounded-lg px-2.5 py-2 text-xs font-medium text-teal-700 hover:bg-teal-50">{t("View")}<Maximize2 size={13} aria-hidden="true" />
          </button>
        )}
        {viewing && <DocumentViewer title={label(viewing.type)} fileName={viewing.file} load={() => api.insurerDocumentBlob(d.id, viewing.id)} onClose={() => setViewing(null)} />}
      </div>
      {focus && (
        <div role="status" className="flex items-start gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-950">
          <div className="min-w-0 flex-1">
            <span className="font-semibold">{codeName(focus.rule_id)}</span>
            <span className="ml-1.5 text-xs font-medium text-amber-800">{t("clause {clause_id}", { clause_id: focus.clause_id })}</span>
            <p className="mt-0.5">{tx(focus.evidence)}</p>
          </div>
          <button onClick={clearFocus} aria-label={t("Clear highlight")} className="rounded-md p-1.5 text-amber-900 hover:bg-amber-100"><X size={16} aria-hidden="true" /></button>
        </div>
      )}
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="min-h-0 flex-1">
        {!tabs.length ? <p className="p-6 text-sm text-slate-600">{t("No documents have been uploaded for this claim yet.")}</p>
          : tab === "bill" ? <BillView d={d} focus={focus ? { ...focus, clause: focus.clause_id } : null} />
          : cur && <DocViewer cid={d.id} doc={cur} />}
      </div>
    </section>
  );
}

const jump = (id) => document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });

// ------------------------------------------------------------------ right: findings and the decision
function Analysis({ d, busy, run, focus, onShow, tab, setTab }) {
  const ev = d.evaluation || {};
  const dec = ev.decision;
  const canDecide = d.state === "REVIEWER_QUEUE";
  // a rule can be shown on the bill when it did not pass, or when it deducted money from some bill line
  const deducting = new Set((dec?.breakdown?.disallowed || []).map((x) => String(x.clause_id)));
  const canShow = (r) => r.status !== "PASS" || deducting.has(String(r.clause_id));
  const tabs = [
    { id: "findings", label: "Findings", count: (d.flags?.length || 0) + (ev.rule_results || []).filter((r) => r.status !== "PASS").length },
    ...(canDecide || d.state === "AWAITING_HOSPITAL" || d.state === "APPROVED" ? [{ id: "decision", label: canDecide ? "Decide" : "Action" }] : []),
    { id: "data", label: "Data" },
    { id: "history", label: "History" },
  ];
  useEffect(() => { if (!tabs.some((t) => t.id === tab)) setTab("findings"); }, [d.id, d.state]);   // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section id="analysis" aria-label={t("Claim analysis")} className="scroll-mt-20 flex min-h-0 min-w-0 flex-col max-lg:order-first overflow-hidden rounded-xl border border-slate-200 bg-white">
      {dec && tab !== "findings" && (
        <div className="space-y-3 border-b border-slate-100 p-4">
          <div className="flex items-center justify-between gap-2">
            <RecBadge rec={dec.recommendation} />
            <span className="text-xs text-slate-600">{dec.needs_reviewer ? t("Needs your attention") : t("Clean claim")}</span>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><div className="mb-1 flex justify-between text-xs text-slate-600"><span>{t("Confidence")}</span><b className="text-slate-900">{Math.round(dec.confidence * 100)}%</b></div><Meter value={dec.confidence} /></div>
            <div><div className="mb-1 flex justify-between text-xs text-slate-600"><span>{t("Risk")}</span><b className="text-slate-900">{Math.round(dec.risk_score * 100)}%</b></div><Meter value={dec.risk_score} invert /></div>
          </div>
        </div>
      )}
      <Tabs tabs={tabs} value={tab} onChange={setTab} className="border-b border-slate-100 p-2" />
      <button type="button" onClick={() => jump("documents")} className="flex min-h-11 items-center justify-center gap-1.5 border-b border-slate-100 text-sm font-medium text-teal-700 hover:bg-teal-50 lg:hidden"><FileText size={15} aria-hidden="true" />{t("See the bill and documents")}</button>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="min-h-0 flex-1 space-y-4 overflow-y-auto bg-slate-50/60 p-4">
        {(tab === "findings" || tab === "decision") && ev.appeal && <AppealPanel d={d} />}
        {tab === "findings" && <>
          {dec && <Recommendation dec={dec} final={ev.final} />}
          {dec?.breakdown && <Breakdown bd={dec.breakdown} pre={isPre(d)} />}
          {ev.missing_docs?.length > 0 && <Card><div className="p-4 text-sm text-orange-800"><b>{t("Missing documents:")}</b> {ev.missing_docs.map(label).join(", ")}{t(". Coverage rules run once these arrive.")}</div></Card>}
          {d.flags.length > 0 && <Flags flags={d.flags} />}
          {ev.rule_results?.length > 0 && <Rules rules={ev.rule_results} onShow={onShow} activeId={focus?.rule_id} canShow={canShow} />}
        </>}
        {tab === "decision" && <>
          {d.state === "REVIEWER_QUEUE" && <ReviewerPanel d={d} busy={busy} run={run} />}
          {d.state === "AWAITING_HOSPITAL" && <HospitalPanel d={d} busy={busy} run={run} />}
          {d.state === "APPROVED" && !isPre(d) && <Card><div className="p-4"><Button className="w-full" loading={busy} onClick={() => run(() => api.settle(d.id))}>{t("Release settlement")}</Button></div></Card>}
        </>}
        {tab === "data" && <Extracted d={d} />}
        {tab === "history" && <>
          <Card><div className="p-4"><Timeline stages={d.tracker.stages} stamps={stageStamps(d.audit)} owner={d.owner} orientation="vertical" /></div></Card>
          <Audit audit={d.audit} />
        </>}
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ the page
export default function Workspace() {
  const { id } = useParams();
  const nav = useNavigate();
  const [list, setList] = useState(null);
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [focus, setFocus] = useState(null);
  const [tab, setTab] = useState("findings");
  const [q, setQ] = useState("");
  const [pendingOnly, setPendingOnly] = useState(true);
  const [toast, setToast] = useState(null);
  const [help, setHelp] = useState(false);

  useEffect(() => { api.claims().then(setList).catch(setError); }, []);
  useEffect(() => {
    setD(null); setFocus(null); setError(null);
    api.claim(id).then(setD).catch(setError);
  }, [id]);

  const pendingCount = (list || []).filter((c) => c.state === "REVIEWER_QUEUE").length;
  const queue = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (list || [])
      .filter((c) => (pendingOnly ? c.state === "REVIEWER_QUEUE" || c.id === +id : true))
      .filter((c) => !s || [c.patient, c.hospital, c.policy_no, String(c.id), c.procedure].some((v) => (v || "").toLowerCase().includes(s)))
      .sort(byPriority);
  }, [list, q, pendingOnly, id]);
  const pos = queue.findIndex((c) => c.id === +id);
  const go = (delta) => { const n = queue[pos + delta]; if (n) nav(`/claims/${n.id}`); };

  // decide / query / settle, then refresh the queue and offer the next claim
  const run = async (fn) => {
    setBusy(true); setError(null);
    const was = d.state;
    try {
      const nd = await fn();
      setD(nd);
      const fresh = await api.claims().catch(() => null);
      if (fresh) setList(fresh);
      if (was === "REVIEWER_QUEUE" && nd.state !== "REVIEWER_QUEUE") {
        const next = (fresh || list || []).filter((c) => c.state === "REVIEWER_QUEUE" && c.id !== nd.id).sort(byPriority)[0];
        setToast({ text: t("Decision recorded: {state}.", { state: label(nd.state.toLowerCase()) }), next });
      }
    } catch (e) { setError(e); }
    setBusy(false);
  };
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(null), 9000); return () => clearTimeout(t); }, [toast]);

  // keyboard: J/K (or arrows) move through the queue, D opens the decision, F the findings, ? shows this list
  useEffect(() => {
    const onKey = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const t = e.target;
      if (t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName)) return;
      const k = e.key.toLowerCase();
      if (k === "j") go(1);
      else if (k === "k") go(-1);
      else if (k === "d") setTab("decision");
      else if (k === "f") setTab("findings");
      else if (e.key === "?") setHelp((h) => !h);
      else if (e.key === "Escape") { setHelp(false); setFocus(null); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // on a phone the documents are below the findings, so showing evidence also goes there
  const onShow = (r) => { const off = focus?.rule_id === r.rule_id; setFocus(off ? null : r); if (!off && window.matchMedia("(max-width: 1023px)").matches) jump("documents"); };

  return (
    <div className="space-y-3">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <Link to="/console" className="inline-flex items-center gap-1 rounded-lg py-1 pr-2 text-sm font-medium text-slate-600 hover:text-teal-700"><ArrowLeft size={15} aria-hidden="true" />{t(" All claims")}</Link>
        {d && <>
          <h1 className="text-lg font-bold sm:text-xl">{kindLabel(d)} #{d.id} · {d.patient || t("Unknown patient")}</h1>
          <StateBadge state={d.state} />
          <TimeLimit claim={d} />
          <span className="hidden text-sm text-slate-600 md:inline">{d.hospital} · {d.policy_no}</span>
        </>}
        <div className="ml-auto flex items-center gap-1">
          <span className="hidden text-xs text-slate-600 sm:inline">{pos >= 0 ? t("{v0} of {length}", { v0: pos + 1, length: queue.length }) : ""}</span>
          <Button variant="outline" size="sm" onClick={() => go(-1)} disabled={pos <= 0} aria-label={t("Previous claim")} title={t("Previous claim (K)")}><ChevronUp size={16} aria-hidden="true" /></Button>
          <Button variant="outline" size="sm" onClick={() => go(1)} disabled={pos < 0 || pos >= queue.length - 1} aria-label={t("Next claim")} title={t("Next claim (J)")}><ChevronDown size={16} aria-hidden="true" /></Button>
          <Button variant="ghost" size="sm" onClick={() => setHelp((h) => !h)} aria-expanded={help} aria-label={t("Keyboard shortcuts")} title={t("Keyboard shortcuts (?)")}><Keyboard size={16} aria-hidden="true" /></Button>
          {d && <Link to={`/track/${d.id}`} target="_blank" className="hidden items-center gap-1 rounded-lg px-2 py-2 text-xs font-medium text-teal-700 hover:bg-teal-50 sm:inline-flex">{t("Patient view ")}<ExternalLink size={13} aria-hidden="true" /></Link>}
        </div>
      </header>

      {help && (
        <Card className="p-4 text-sm">
          <p className="mb-2 font-semibold">{t("Keyboard shortcuts")}</p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-slate-700">
            {[["J / K", "Next / previous claim in the queue"], ["D", "Open the decision tab"], ["F", "Open the findings tab"], ["Esc", "Clear the highlighted evidence"], ["?", "Show or hide this list"]].map(([k, desc]) => (
              <div key={k} className="contents"><dt><kbd className="rounded border border-slate-300 bg-slate-50 px-1.5 py-0.5 font-mono text-xs">{k}</kbd></dt><dd>{t(desc)}</dd></div>
            ))}
          </dl>
        </Card>
      )}
      <ErrorBox error={error} retry={!d} />
      {d?.tracker?.delay_reason && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{tx(d.tracker.delay_reason)}</p>}

      <div className="grid grid-cols-1 gap-3 lg:h-[calc(100vh-10.5rem)] lg:min-h-[32rem] lg:grid-cols-[minmax(0,1fr)_24rem] xl:grid-cols-[16.5rem_minmax(0,1fr)_25rem]">
        <QueueRail list={list && queue} activeId={+id} q={q} setQ={setQ} pendingOnly={pendingOnly} setPendingOnly={setPendingOnly} pendingCount={pendingCount} />
        {d ? <>
          <Viewer key={d.id} d={d} focus={focus} clearFocus={() => setFocus(null)} />
          <Analysis d={d} busy={busy} run={run} focus={focus} onShow={onShow} tab={tab} setTab={setTab} />
        </> : (
          <div className="space-y-3 lg:col-span-2" aria-busy="true">
            <Skeleton className="h-96" />
          </div>
        )}
      </div>

      {d?.state === "REVIEWER_QUEUE" && (
        <div className="fixed inset-x-3 bottom-[calc(5.75rem+env(safe-area-inset-bottom))] z-20 rounded-2xl border border-slate-200 bg-white px-4 py-2.5 shadow-lg sm:inset-x-0 sm:bottom-0 sm:rounded-none sm:border-x-0 sm:border-b-0 sm:shadow-none lg:hidden">
          <Button className="w-full" onClick={() => { setTab("decision"); jump("analysis"); }}>{t("Decide this claim")}</Button>
        </div>
      )}
      {toast && (
        <div role="status" className="fixed bottom-40 left-1/2 z-40 flex w-max max-w-[92vw] sm:bottom-20 lg:bottom-5 -translate-x-1/2 items-center gap-3 rounded-xl bg-[#0f2a43] px-4 py-3 text-sm text-white shadow-xl">
          <span>{toast.text}</span>
          {toast.next
            ? <button onClick={() => { nav(`/claims/${toast.next.id}`); setToast(null); }} className="inline-flex items-center gap-1 rounded-lg bg-white/15 px-3 py-1.5 font-medium hover:bg-white/25">{t("Next: #{id} ", { id: toast.next.id })}<ArrowRight size={14} aria-hidden="true" /></button>
            : <span className="text-[#cbd5e1]">{t("Your queue is clear.")}</span>}
          <button onClick={() => setToast(null)} aria-label={t("Dismiss")} className="rounded p-1 text-[#cbd5e1] hover:text-white"><X size={15} aria-hidden="true" /></button>
        </div>
      )}
    </div>
  );
}
