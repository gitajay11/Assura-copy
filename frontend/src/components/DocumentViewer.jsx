import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Download, FileText, Loader2, X } from "lucide-react";
import { t } from "../lib/i18n";

/**
 * A floating viewer for an uploaded document: shows it on the same page (images, PDFs, text) with a Download button,
 * instead of opening a new browser tab. `load()` must resolve to { url, type } (an object URL; revoked here on close).
 */
export default function DocumentViewer({ title, fileName, load, onClose }) {
  const [doc, setDoc] = useState(null);
  const [error, setError] = useState("");
  const closeBtn = useRef(null);
  const cb = useRef({ load, onClose });
  cb.current = { load, onClose };   // callers pass fresh closures each render; the effects below must run once

  useEffect(() => {
    let alive = true, made = null;
    cb.current.load().then((d) => { made = d.url; if (alive) setDoc(d); else URL.revokeObjectURL(d.url); })
      .catch((e) => alive && setError(e.message || t("Could not open the document")));
    return () => { alive = false; if (made) URL.revokeObjectURL(made); };
  }, []);

  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); cb.current.onClose(); } };
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeBtn.current?.focus();
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = prev; };
  }, []);

  const type = doc?.type || "";
  const isImg = type.startsWith("image/");
  const isFrame = type === "application/pdf" || type.startsWith("text/");

  return createPortal(
    <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/75 p-3 backdrop-blur-sm sm:p-6" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-label={title} className="flex h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center gap-3 border-b border-slate-200 px-4 py-3">
          <FileText size={18} className="shrink-0 text-teal-700" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-sm font-semibold">{title}</h2>
            {fileName && <p className="truncate text-xs text-slate-600">{fileName}</p>}
          </div>
          {doc && (
            <a href={doc.url} download={fileName || title} className="inline-flex min-h-10 items-center gap-1.5 rounded-lg bg-[#0f766e] px-3.5 text-sm font-semibold text-white hover:bg-[#115e59]">
              <Download size={15} aria-hidden="true" />{t("Download")}</a>)}
          <button ref={closeBtn} type="button" onClick={onClose} aria-label={t("Close")} className="flex h-10 w-10 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100 hover:text-slate-900">
            <X size={18} aria-hidden="true" /></button>
        </div>
        <div className="flex min-h-0 flex-1 items-center justify-center bg-slate-100">
          {error ? <p role="alert" className="px-6 text-center text-sm text-red-700">{error}</p>
            : !doc ? <span className="inline-flex items-center gap-2 text-sm text-slate-600"><Loader2 size={18} className="animate-spin" aria-hidden="true" />{t("Loading document...")}</span>
            : isImg ? <img src={doc.url} alt={title} className="doc-frame max-h-full max-w-full object-contain" />
            : isFrame ? <iframe src={doc.url} title={title} className="doc-frame h-full w-full border-0" />
            : <p className="px-6 text-center text-sm text-slate-600">{t("This file type can't be previewed here. Use Download to open it.")}</p>}
        </div>
      </div>
    </div>, document.body);
}
