import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, BadgeCheck, Check, CircleAlert, FilePlus2, FileText, Loader2, Paperclip, Plus, X } from "lucide-react";
import { api } from "../../lib/api";
import { cn, guessDoc } from "../../lib/utils";
import { Button, Card, CardBody } from "../../components/ui/ui";
import { ErrorBox } from "../../components/shared";
import DropZone from "../../components/DropZone";
import { locale, t } from "../../lib/i18n";

const niceDate = (d) => new Date(d + "T00:00:00").toLocaleDateString(locale(), { day: "2-digit", month: "short", year: "numeric" });

// what the insurer needs (mirrors completeness rules on the server) and what helps
const DOCS = {
  bill: ["Hospital bill", "Itemised final bill"],
  discharge_summary: ["Discharge summary", "Diagnosis, treatment and dates"],
  preauth_form: ["Pre-authorisation form", "Signed form from the admission"],
  id_proof: ["Patient ID proof", "Government photo ID"],
  prescription: ["Prescription", "Helps explain why treatment was needed"],
  lab_report: ["Lab or scan reports", "Supports the diagnosis"],
  policy: ["Policy schedule", "If the patient has a copy"],
};
const REQUIRED = { discharge: ["bill", "discharge_summary", "preauth_form", "id_proof"], preauth: ["preauth_form", "id_proof"] };
const OPTIONAL = ["prescription", "lab_report", "policy"];
const KINDS = [
  ["preauth", "Pre-authorization", "Before admission: ask the insurer to approve cashless treatment and tell you the limit."],
  ["discharge", "Discharge claim", "After treatment: send the final bill and discharge papers for payment."],
];
const DRAFT_KEY = "assura_hospital_draft";
const readDraft = () => { try { return JSON.parse(localStorage.getItem(DRAFT_KEY)) || null; } catch { return null; } };
const writeDraft = (v) => { try { v ? localStorage.setItem(DRAFT_KEY, JSON.stringify(v)) : localStorage.removeItem(DRAFT_KEY); } catch { /* storage unavailable: the draft is just not kept */ } };
const kb = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

// defined at module level so the inputs inside keep focus while typing
const Step = ({ n, title, children, done }) => (
  <section className="space-y-3" aria-labelledby={`step-${n}`}>
    <div className="flex items-center gap-2.5">
      <span className={cn("flex h-7 w-7 items-center justify-center rounded-full text-sm font-semibold", done ? "bg-emerald-600 text-white" : "bg-teal-600 text-white")}>
        {done ? <Check size={15} aria-label="completed" /> : n}
      </span>
      <h2 id={`step-${n}`} className="text-base font-semibold text-slate-900">{title}</h2>
    </div>
    <div className="pl-0 sm:pl-10">{children}</div>
  </section>
);

// Step 1: type and insurance provider -> Step 2: policy number (verified live) -> Step 3: documents against a checklist
export default function HospitalSubmit() {
  const nav = useNavigate();
  const slotInput = useRef();
  const pendingSlot = useRef(null);
  const [kind, setKind] = useState("discharge");
  const [providers, setProviders] = useState([]);
  const [provider, setProvider] = useState("");
  const [policy, setPolicy] = useState("");
  const [check, setCheck] = useState({ state: "idle" });   // idle | checking | ok | bad
  const [items, setItems] = useState([]);                  // [{ id, file, slot }]
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [restored, setRestored] = useState(false);

  useEffect(() => { api.providers().then(setProviders).catch(setError); }, []);

  // restore an unfinished draft (the choices only: files cannot be kept by the browser)
  useEffect(() => {
    const d = readDraft();
    if (d && (d.provider || d.policy)) { setKind(d.kind || "discharge"); setProvider(d.provider || ""); setPolicy(d.policy || ""); setRestored(true); }
  }, []);
  useEffect(() => { if (provider || policy) writeDraft({ kind, provider, policy }); }, [kind, provider, policy]);

  // verify the policy number against the chosen provider as the user types (debounced)
  useEffect(() => {
    if (!provider || policy.trim().length < 6) { setCheck({ state: "idle" }); return; }
    setCheck({ state: "checking" });
    const t = setTimeout(() => {
      api.policyCheck(provider, policy)
        .then((r) => setCheck({ state: "ok", ...r }))
        .catch((e) => setCheck({ state: "bad", message: e.message }));
    }, 450);
    return () => clearTimeout(t);
  }, [provider, policy]);

  const add = (files, slot = null) =>
    setItems((cur) => [...cur, ...files.map((file) => ({ id: `${file.name}-${file.size}-${Math.random().toString(36).slice(2, 7)}`, file, slot: slot || guessDoc(file.name) }))]);
  const setSlot = (id, slot) => setItems((cur) => cur.map((x) => (x.id === id ? { ...x, slot: slot || null } : x)));
  const drop = (id) => setItems((cur) => cur.filter((x) => x.id !== id));
  const pick = (slot) => { pendingSlot.current = slot; slotInput.current.click(); };

  const required = REQUIRED[kind];
  const have = (slot) => items.filter((x) => x.slot === slot);
  const doneCount = required.filter((s) => have(s).length).length;
  const unsorted = items.filter((x) => !x.slot);
  const docsLocked = check.state !== "ok";
  const ready = check.state === "ok" && items.length > 0;
  const providerName = providers.find((p) => p.id === provider)?.name;

  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      const claim = await api.hospitalSubmit(items.map((x) => x.file), provider, policy, kind);
      writeDraft(null);
      nav(`/hospital/claims/${claim.id}`);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  const clearDraft = () => { writeDraft(null); setProvider(""); setPolicy(""); setKind("discharge"); setRestored(false); };

  const row = (slot, isRequired) => {
    const [title, text] = DOCS[slot].map((x) => t(x));
    const got = have(slot);
    return (
      <li key={slot} className="flex items-start gap-3 px-3 py-3">
        <span className={cn("mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full", got.length ? "bg-emerald-600 text-white" : isRequired ? "border-2 border-slate-300" : "border-2 border-dashed border-slate-300")}>
          {got.length > 0 && <Check size={14} aria-hidden="true" />}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-slate-900">{title} {!isRequired && <span className="text-xs font-normal text-slate-600">{t("(optional)")}</span>}
            <span className="sr-only">{got.length ? t(" , added") : isRequired ? t(" , still needed") : ""}</span></p>
          <p className="text-xs text-slate-600">{got.length ? got.map((g) => g.file.name).join(", ") : text}</p>
        </div>
        <button type="button" disabled={docsLocked} onClick={() => pick(slot)} aria-label={got.length ? t("Add another file for {title}", { title }) : t("Add {title}", { title })}
          className="inline-flex min-h-9 shrink-0 items-center gap-1 rounded-lg px-2.5 text-xs font-medium text-teal-700 hover:bg-teal-50 disabled:opacity-40 disabled:hover:bg-transparent">
          <Plus size={14} aria-hidden="true" /> {got.length ? t("More") : t("Add")}
        </button>
      </li>
    );
  };

  return (
    <div className="mx-auto max-w-7xl space-y-4">
      <Link to="/hospital" className="inline-flex min-h-10 items-center gap-1 rounded-lg pr-2 text-sm font-medium text-slate-600 hover:text-teal-700"><ArrowLeft size={15} aria-hidden="true" />{t(" Dashboard")}</Link>
      <div>
        <h1 className="text-2xl font-bold">{kind === "preauth" ? t("Request a pre-authorization") : t("Raise a discharge claim")}</h1>
        <p className="text-sm text-slate-600">{t("Three short steps. Anything you forget is asked for afterwards, so nothing is lost.")}</p>
      </div>
      {restored && (
        <div role="status" className="flex flex-wrap items-center gap-2 rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          <span>{t("We restored your unfinished draft. Files have to be added again.")}</span>
          <button onClick={clearDraft} className="ml-auto font-medium underline-offset-2 hover:underline">{t("Start over")}</button>
        </div>
      )}

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_24rem]">
        <Card>
          <CardBody className="space-y-8 p-5 sm:p-6">
            <div className="grid gap-3 sm:grid-cols-2" role="group" aria-label={t("What are you submitting?")}>
              {KINDS.map(([k, title, text]) => (
                <button key={k} type="button" onClick={() => setKind(k)} aria-pressed={kind === k}
                  className={cn("rounded-xl border p-4 text-left transition", kind === k ? "border-teal-500 bg-teal-50 ring-2 ring-teal-100" : "border-slate-200 hover:bg-slate-50")}>
                  <div className="font-semibold">{t(title)}</div>
                  <div className="mt-0.5 text-xs text-slate-600">{t(text)}</div>
                </button>
              ))}
            </div>

            <Step n={1} title={t("Insurance provider")} done={!!provider}>
              <select aria-label={t("Insurance provider")} value={provider} onChange={(e) => setProvider(e.target.value)}
                className="h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm outline-none hover:border-slate-400 focus:border-teal-500 focus:ring-2 focus:ring-teal-100">
                <option value="">{t("Select the patient's insurance provider")}</option>
                {providers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </Step>

            <Step n={2} title={t("Policy number")} done={check.state === "ok"}>
              <div className="relative">
                <input value={policy} onChange={(e) => setPolicy(e.target.value.toUpperCase())} disabled={!provider}
                  placeholder={provider ? t("e.g. ASR-HLT-22-0107") : t("Choose a provider first")} spellCheck={false}
                  aria-label={t("Policy number")} aria-invalid={check.state === "bad"} autoComplete="off"
                  className={cn("h-11 w-full rounded-lg border bg-white px-3 pr-11 text-sm outline-none focus:ring-2 disabled:bg-slate-50 disabled:text-slate-500",
                    check.state === "bad" ? "border-red-400 focus:ring-red-100" : check.state === "ok" ? "border-emerald-400 focus:ring-emerald-100" : "border-slate-300 hover:border-slate-400 focus:border-teal-500 focus:ring-teal-100")} />
                <span className="absolute right-3.5 top-3">
                  {check.state === "checking" && <Loader2 size={18} className="animate-spin text-slate-500" aria-hidden="true" />}
                  {check.state === "ok" && <BadgeCheck size={20} className="text-emerald-600" aria-hidden="true" />}
                  {check.state === "bad" && <CircleAlert size={20} className="text-red-600" aria-hidden="true" />}
                </span>
              </div>
              <div aria-live="polite">
                {check.state === "checking" && <p className="sr-only">{t("Checking policy number")}</p>}
                {check.state === "ok" && (
                  <p className="mt-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-900">{t("Policy found: ")}<b>{check.holder_name}</b>{t(" · {plan} · valid until {niceDate}", { plan: check.plan, niceDate: niceDate(check.valid_until) })}
                  </p>
                )}
                {check.state === "bad" && <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{check.message}</p>}
              </div>
            </Step>

            <Step n={3} title={t("Documents")} done={doneCount === required.length && items.length > 0}>
              <div className="space-y-4">
                <p className="text-sm text-slate-600">{t("Drop everything at once. We match files to the checklist by name, and the system reads the content to confirm.{v1}Handwritten prescriptions and scans are read too.", { v1: " " })}</p>
                <DropZone onFiles={(f) => add(f)} disabled={docsLocked} />
                {docsLocked && <p className="text-xs text-slate-600">{t("Choose a provider and enter a valid policy number to add documents.")}</p>}

                <div className={cn("overflow-hidden rounded-xl border border-slate-200", docsLocked && "opacity-60")}>
                  <p className="border-b border-slate-100 bg-slate-50 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-600">{t("Needed ({doneCount} of {length})", { doneCount, length: required.length })}</p>
                  <ul className="divide-y divide-slate-100">{required.map((s) => row(s, true))}</ul>
                  <p className="border-y border-slate-100 bg-slate-50 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-600">{t("Helpful extras")}</p>
                  <ul className="divide-y divide-slate-100">{OPTIONAL.map((s) => row(s, false))}</ul>
                </div>

                {unsorted.length > 0 && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-3">
                    <p className="mb-2 text-sm font-medium text-amber-950">{t("{length} file{s} we could not match by name. Say what each one is, or leave it and the system will work it out.", { length: unsorted.length, s: unsorted.length > 1 ? "s" : "" })}</p>
                    <ul className="space-y-2">
                      {unsorted.map((x) => (
                        <li key={x.id} className="flex flex-wrap items-center gap-2 rounded-lg bg-white px-3 py-2 text-sm">
                          <FileText size={15} className="shrink-0 text-slate-500" aria-hidden="true" />
                          <span className="min-w-0 flex-1 truncate">{x.file.name} <span className="text-xs text-slate-600">{kb(x.file.size)}</span></span>
                          <select aria-label={t("What is {name}?", { name: x.file.name })} value="" onChange={(e) => setSlot(x.id, e.target.value)} className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-xs">
                            <option value="">{t("Not sure")}</option>
                            {[...required, ...OPTIONAL].map((s) => <option key={s} value={s}>{t(DOCS[s][0])}</option>)}
                          </select>
                          <button type="button" aria-label={t("Remove {name}", { name: x.file.name })} onClick={() => drop(x.id)} className="flex h-9 w-9 items-center justify-center rounded-md text-slate-500 hover:bg-red-50 hover:text-red-600"><X size={16} aria-hidden="true" /></button>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </Step>
          </CardBody>
        </Card>

        <aside aria-label={t("Claim summary")} className="space-y-3 lg:sticky lg:top-24">
          <Card>
            <CardBody className="space-y-4">
              <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-600">{t("Summary")}</h2>
              <dl className="space-y-2.5 text-sm">
                <div className="flex justify-between gap-3"><dt className="text-slate-600">{t("Type")}</dt><dd className="text-right font-medium">{kind === "preauth" ? t("Pre-authorization") : t("Discharge claim")}</dd></div>
                <div className="flex justify-between gap-3"><dt className="text-slate-600">{t("Insurer")}</dt><dd className="text-right font-medium">{providerName || t("Not chosen")}</dd></div>
                <div className="flex justify-between gap-3"><dt className="text-slate-600">{t("Patient")}</dt><dd className="text-right font-medium">{check.state === "ok" ? check.holder_name : "-"}</dd></div>
                <div className="flex justify-between gap-3"><dt className="text-slate-600">{t("Files")}</dt><dd className="font-medium">{items.length}</dd></div>
              </dl>
              <div>
                <div className="mb-1 flex justify-between text-xs text-slate-600"><span>{t("Required documents")}</span><b className="text-slate-900">{t("{doneCount} of {length}", { doneCount, length: required.length })}</b></div>
                <div className="h-2 rounded-full bg-slate-100" role="progressbar" aria-valuemin={0} aria-valuemax={required.length} aria-valuenow={doneCount} aria-label={t("Required documents added")}>
                  <div className="h-2 rounded-full bg-emerald-500 transition-[width] duration-300" style={{ width: `${(doneCount / required.length) * 100}%` }} />
                </div>
              </div>
              <ErrorBox error={error} />
              <Button size="lg" onClick={go} disabled={!ready} loading={busy} className="w-full">
                {busy ? t("Reading documents...") : kind === "preauth" ? t("Submit pre-authorization") : t("Submit claim")}
              </Button>
              {busy && <p className="text-xs text-slate-600">{t("Scans can take up to a minute to read. Please keep this page open.")}</p>}
              {!busy && ready && doneCount < required.length && (
                <p className="flex items-start gap-1.5 text-xs text-slate-600"><Paperclip size={13} className="mt-0.5 shrink-0" aria-hidden="true" />{t(" {v1} document{s} not matched by name. You can still submit; we will ask for anything that is really missing.", { v1: required.length - doneCount, s: required.length - doneCount > 1 ? "s" : "" })}</p>
              )}
              {!ready && <p className="flex items-start gap-1.5 text-xs text-slate-600"><FilePlus2 size={13} className="mt-0.5 shrink-0" aria-hidden="true" />{t(" Add a verified policy and at least one file to submit.")}</p>}
            </CardBody>
          </Card>
        </aside>
      </div>

      <input ref={slotInput} type="file" multiple accept=".pdf,.jpg,.jpeg,.png" hidden tabIndex={-1}
        onChange={(e) => { add([...e.target.files], pendingSlot.current); e.target.value = ""; }} />
    </div>
  );
}
