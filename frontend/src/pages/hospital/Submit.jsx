import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { BadgeCheck, CircleAlert, FileUp, Loader2, X } from "lucide-react";
import { api } from "../../lib/api";
import { cn } from "../../lib/utils";
import { Button, Card, CardBody, CardHeader } from "../../components/ui/ui";
import { ErrorBox } from "../../components/shared";

const niceDate = (d) => new Date(d + "T00:00:00").toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });

// defined at module level so the inputs inside keep focus while typing
const Step = ({ n, title, children, done }) => (
  <div className="space-y-2">
    <div className="flex items-center gap-2">
      <span className={cn("flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold", done ? "bg-emerald-500 text-white" : "bg-teal-600 text-white")}>{done ? "✓" : n}</span>
      <h3 className="text-sm font-semibold text-slate-700">{title}</h3>
    </div>
    <div className="pl-8">{children}</div>
  </div>
);

// Step 1: insurance provider -> Step 2: policy number (verified live) -> Step 3: documents
export default function HospitalSubmit() {
  const nav = useNavigate();
  const input = useRef();
  const [kind, setKind] = useState("discharge");
  const [providers, setProviders] = useState([]);
  const [provider, setProvider] = useState("");
  const [policy, setPolicy] = useState("");
  const [check, setCheck] = useState({ state: "idle" });   // idle | checking | ok | bad
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => { api.providers().then(setProviders).catch(setError); }, []);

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

  const add = (list) => setFiles((f) => [...f, ...list]);
  const ready = check.state === "ok" && files.length > 0;
  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      nav(`/hospital/claims/${(await api.hospitalSubmit(files, provider, policy, kind)).id}`);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-3">
      <Link to="/hospital" className="text-sm text-slate-500 hover:text-teal-700">← Dashboard</Link>
      <Card>
        <CardHeader title={kind === "preauth" ? "Request a pre-authorization" : "Raise a discharge claim"} />
        <CardBody className="space-y-6">
          <div className="grid gap-3 sm:grid-cols-2">
            {[["preauth", "Pre-authorization", "Before admission: ask the insurer to approve cashless treatment and tell you the limit."],
              ["discharge", "Discharge claim", "After treatment: send the final bill and discharge papers for payment."]].map(([k, title, text]) => (
              <button key={k} type="button" onClick={() => setKind(k)}
                className={cn("rounded-xl border p-3 text-left transition", kind === k ? "border-teal-500 bg-teal-50 ring-2 ring-teal-100" : "border-slate-200 hover:bg-slate-50")}>
                <div className="font-semibold">{title}</div>
                <div className="mt-0.5 text-xs text-slate-500">{text}</div>
              </button>
            ))}
          </div>

          <Step n={1} title="Insurance provider" done={!!provider}>
            <select value={provider} onChange={(e) => setProvider(e.target.value)}
              className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100">
              <option value="">Select the patient's insurance provider</option>
              {providers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </Step>

          <Step n={2} title="Policy number" done={check.state === "ok"}>
            <div className="relative">
              <input value={policy} onChange={(e) => setPolicy(e.target.value.toUpperCase())} disabled={!provider}
                placeholder={provider ? "e.g. ASR-HLT-22-0107" : "Choose a provider first"} spellCheck={false}
                className={cn("h-10 w-full rounded-lg border bg-white px-3 pr-10 text-sm outline-none focus:ring-2 disabled:bg-slate-50 disabled:text-slate-400",
                  check.state === "bad" ? "border-red-400 focus:ring-red-100" : check.state === "ok" ? "border-emerald-400 focus:ring-emerald-100" : "border-slate-300 focus:border-teal-500 focus:ring-teal-100")} />
              <span className="absolute right-3 top-2.5">
                {check.state === "checking" && <Loader2 size={16} className="animate-spin text-slate-400" />}
                {check.state === "ok" && <BadgeCheck size={18} className="text-emerald-500" />}
                {check.state === "bad" && <CircleAlert size={18} className="text-red-500" />}
              </span>
            </div>
            {check.state === "ok" && (
              <p className="mt-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                Policy found: <b>{check.holder_name}</b> · {check.plan} · valid until {niceDate(check.valid_until)}
              </p>
            )}
            {check.state === "bad" && <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{check.message}</p>}
          </Step>

          <Step n={3} title="Documents" done={files.length > 0}>
            <div className={cn("space-y-3", check.state !== "ok" && "pointer-events-none opacity-50")}>
              <p className="text-sm text-slate-600">
                {kind === "preauth"
                  ? "Upload the pre-authorisation form and the patient ID. Add the doctor's prescription and any lab or scan reports so the insurer can see why admission is needed."
                  : "Upload the hospital bill, discharge summary, pre-authorisation form and patient ID. Add the prescription, lab reports or the policy schedule if you have them."}
                {" "}PDF, JPG or PNG; handwritten prescriptions and scans are read too. Anything missing is asked for here.
              </p>
              <div onClick={() => input.current.click()} onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => { e.preventDefault(); add(e.dataTransfer.files); }}
                className="flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed border-slate-300 py-9 text-slate-500 hover:border-teal-400 hover:bg-teal-50/40">
                <FileUp /><span className="text-sm">Drop files here or click to browse</span>
                <input ref={input} type="file" multiple accept=".pdf,.jpg,.jpeg,.png" hidden onChange={(e) => add(e.target.files)} />
              </div>
              {files.length > 0 && (
                <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
                  {files.map((f, i) => (
                    <li key={i} className="flex items-center justify-between px-3 py-2">
                      <span className="truncate">{f.name} <span className="text-xs text-slate-400">{Math.round(f.size / 1024)} KB</span></span>
                      <button className="text-slate-400 hover:text-red-600" onClick={() => setFiles(files.filter((_, j) => j !== i))}><X size={16} /></button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            {check.state !== "ok" && <p className="mt-2 text-xs text-slate-400">Choose a provider and enter a valid policy number to upload documents.</p>}
          </Step>

          <ErrorBox error={error} />
          <Button size="lg" onClick={go} disabled={!ready || busy} className="w-full">
            {busy ? "Reading documents... this can take a minute for scans" : kind === "preauth" ? "Submit pre-authorization" : "Submit claim"}
          </Button>
        </CardBody>
      </Card>
    </div>
  );
}
