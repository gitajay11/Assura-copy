import { useState } from "react";
import { Download, Loader2 } from "lucide-react";
import { cn } from "../lib/utils";
import { t } from "../lib/i18n";

/** Saves a file: shows that it is being prepared, and says so if it could not be downloaded. `save()` returns a promise. */
export default function DownloadButton({ save, label, className }) {
  const [state, setState] = useState("");        // "" | "busy" | "failed"
  const run = async () => {
    if (state === "busy") return;
    setState("busy");
    try { await save(); setState(""); } catch { setState("failed"); }
  };
  return (
    <div className="shrink-0">
      <button type="button" onClick={run} aria-busy={state === "busy"}
        className={cn("inline-flex min-h-11 items-center gap-1.5 rounded-lg px-3.5 text-sm font-semibold transition focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-offset-2 focus-visible:outline-sky-600", className)}>
        {state === "busy" ? <Loader2 size={16} className="animate-spin" aria-hidden="true" /> : <Download size={16} aria-hidden="true" />}
        {state === "busy" ? t("Preparing...") : label}
      </button>
      <p role="status" className="max-w-48 text-xs">{state === "failed" && t("Could not download. Please try again.")}</p>
    </div>
  );
}
