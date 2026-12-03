import { t } from "../lib/i18n";
import { useRef, useState } from "react";
import { FileUp } from "lucide-react";
import { cn } from "../lib/utils";

/** Keyboard-accessible drop area. Calls `onFiles(File[])` for dropped or chosen files. */
export default function DropZone({ onFiles, disabled, title = "Drop files here or click to browse", hint = "PDF, JPG or PNG", className }) {
  const input = useRef();
  const [over, setOver] = useState(false);
  const open = () => !disabled && input.current.click();
  return (
    <div role="button" tabIndex={disabled ? -1 : 0} aria-disabled={disabled || undefined} aria-label={`${t(title)}. ${t(hint)}`}
      onClick={open} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } }}
      onDragOver={(e) => { e.preventDefault(); if (!disabled) setOver(true); }} onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); if (!disabled) onFiles([...e.dataTransfer.files]); }}
      className={cn("flex cursor-pointer flex-col items-center gap-1.5 rounded-xl border-2 border-dashed px-4 py-8 text-center transition",
        over ? "border-teal-500 bg-teal-50" : "border-slate-300 hover:border-teal-400 hover:bg-teal-50/40",
        disabled && "pointer-events-none opacity-50", className)}>
      <span className="flex h-11 w-11 items-center justify-center rounded-full bg-teal-50 text-teal-600"><FileUp size={22} aria-hidden="true" /></span>
      <span className="text-sm font-medium text-slate-800">{t(title)}</span>
      <span className="text-xs text-slate-600">{t(hint)}</span>
      <input ref={input} type="file" multiple accept=".pdf,.jpg,.jpeg,.png" hidden tabIndex={-1}
        onChange={(e) => { onFiles([...e.target.files]); e.target.value = ""; }} />
    </div>
  );
}
