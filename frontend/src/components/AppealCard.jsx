import { useState } from "react";
import { CheckCircle2, Eye, FileText, Hourglass, Scale, X, XCircle } from "lucide-react";
import { api } from "../lib/api";
import { cn } from "../lib/utils";
import { locale, t } from "../lib/i18n";
import { Button, Card, CardBody, CardHeader, Textarea } from "./ui/ui";
import { ErrorBox } from "./shared";
import DocumentViewer from "./DocumentViewer";
import DropZone from "./DropZone";

const MIN = 20, MAX = 2000, MAX_FILES = 5;   // the server checks the same limits
const day = (iso) => new Date(iso).toLocaleDateString(locale(), { day: "numeric", month: "long", year: "numeric" });

/** The files sent with an appeal, each with a View button. `load(name)` fetches one as an object URL. */
export function AppealFiles({ files, load }) {
  const [viewing, setViewing] = useState(null);
  if (!files?.length) return null;
  return (
    <>
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white text-sm">
        {files.map((f) => (
          <li key={f} className="flex items-center gap-2 px-3 py-2">
            <FileText size={16} className="shrink-0 text-teal-600" aria-hidden="true" />
            <span className="min-w-0 flex-1 truncate">{f}</span>
            <Button variant="outline" size="sm" onClick={() => setViewing(f)} aria-label={t("View {v0}", { v0: f })}><Eye size={14} aria-hidden="true" />{t(" View")}</Button>
          </li>
        ))}
      </ul>
      {viewing && <DocumentViewer title={t("Sent with the appeal")} fileName={viewing} load={() => load(viewing)} onClose={() => setViewing(null)} />}
    </>
  );
}

const STATUS = {
  open: { Icon: Hourglass, tone: "text-sky-900 bg-sky-50", text: "A different reviewer, not the one who made the first decision, is looking at your claim. You do not need to do anything." },
  approved: { Icon: CheckCircle2, tone: "text-emerald-900 bg-emerald-50", text: "Your appeal was accepted and the claim is approved." },
  rejected: { Icon: XCircle, tone: "text-red-900 bg-red-50", text: "A different reviewer looked at your appeal and the decision has not changed. If you still disagree, you can complain to the Insurance Ombudsman, free of charge." },
};

/** The patient's side of an appeal: raise one while it is allowed, then follow it. */
export default function AppealCard({ claim, onDone }) {
  const a = claim.appeal;
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const length = reason.trim().length;

  const send = async (e) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true); setError(null);
    try { onDone(await api.patientAppeal(claim.id, reason.trim(), files)); window.scrollTo({ top: 0, behavior: "smooth" }); }
    catch (err) { setError(err); }
    setBusy(false);
  };
  // a second file with the same name replaces the first, as on the server
  const add = (more) => setFiles((cur) => [...cur.filter((f) => !more.some((m) => m.name === f.name)), ...more].slice(0, MAX_FILES));

  if (a.status) {
    const { Icon, tone, text } = STATUS[a.status];
    return (
      <Card>
        <CardHeader title={t("Your appeal")} right={<Scale size={18} className="text-teal-600" aria-hidden="true" />} />
        <CardBody className="space-y-4 text-sm">
          <p className={cn("flex gap-2.5 rounded-lg px-3 py-2.5", tone)}><Icon size={18} className="mt-0.5 shrink-0" aria-hidden="true" /><span>{t(text)}</span></p>
          <div>
            <p className="text-xs text-slate-600">{t("You wrote on {date}", { date: day(a.raised_at) })}</p>
            <p className="mt-1 whitespace-pre-line break-words text-slate-800">{a.reason}</p>
          </div>
          <AppealFiles files={a.files} load={(n) => api.patientAppealBlob(claim.id, n)} />
        </CardBody>
      </Card>
    );
  }

  if (!a.can_appeal) return (
    <Card><CardBody className="text-sm text-slate-700">{t("The time to appeal ended on {date}.", { date: day(a.until) })}</CardBody></Card>
  );

  return (
    <Card className="border-teal-300">
      <CardHeader title={t("Think this is wrong? You can appeal")} right={<Scale size={18} className="text-teal-600" aria-hidden="true" />} />
      <CardBody className="space-y-4 text-sm">
        <p className="text-slate-700">{t("A different reviewer will look at your claim again. You can appeal once, until {date}.", { date: day(a.until) })}</p>
        {!open ? (
          <Button size="lg" className="w-full sm:w-auto" onClick={() => setOpen(true)}>{t("Appeal this decision")}</Button>
        ) : (
          <form onSubmit={send} className="space-y-4">
            <label className="block space-y-1.5 font-medium text-slate-800">{t("Why do you think the decision is wrong?")}
              <Textarea rows={5} autoFocus maxLength={MAX} value={reason} onChange={(e) => setReason(e.target.value)} aria-describedby="appeal-hint"
                placeholder={t("For example: the treatment was after an accident, and my doctor's letter explains it.")} />
            </label>
            <p id="appeal-hint" className="-mt-2 flex justify-between gap-3 text-xs text-slate-600">
              <span>{length < MIN ? t("Write at least {n} characters. You can write in your own language.", { n: MIN }) : ""}</span><span className="tabular">{length}/{MAX}</span>
            </p>
            <div className="space-y-2">
              <p className="font-medium text-slate-800">{t("Documents that support you (optional)")}</p>
              <DropZone onFiles={add} disabled={files.length >= MAX_FILES} title={t("Add a doctor's letter, report or bill")} hint={t("PDF, JPG or PNG, up to {n} files", { n: MAX_FILES })} className="py-5" />
              {files.length > 0 && (
                <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
                  {files.map((f) => (
                    <li key={f.name} className="flex items-center gap-2 px-3 py-1">
                      <FileText size={15} className="shrink-0 text-slate-500" aria-hidden="true" />
                      <span className="min-w-0 flex-1 truncate">{f.name}</span>
                      <button type="button" aria-label={t("Remove {name}", { name: f.name })} onClick={() => setFiles(files.filter((x) => x !== f))} className="flex h-10 w-10 items-center justify-center rounded-md text-slate-500 hover:bg-red-50 hover:text-red-600"><X size={16} aria-hidden="true" /></button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <ErrorBox error={error} />
            <div className="flex flex-wrap gap-2">
              <Button size="lg" loading={busy} disabled={length < MIN}>{busy ? t("Sending...") : t("Send my appeal")}</Button>
              <Button type="button" variant="outline" size="lg" disabled={busy} onClick={() => setOpen(false)}>{t("Cancel")}</Button>
            </div>
          </form>
        )}
      </CardBody>
    </Card>
  );
}
