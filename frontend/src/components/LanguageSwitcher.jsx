import { Languages } from "lucide-react";
import { LANGUAGES, t, useLang } from "../lib/i18n";
import { cn } from "../lib/utils";

/** Picks the display language for every portal. The choice is remembered in this browser. */
export default function LanguageSwitcher({ className }) {
  const { lang, setLang } = useLang();
  return (
    <label className={cn("relative flex h-10 shrink-0 items-center gap-1 rounded-lg px-2 text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 focus-within:outline focus-within:outline-[3px] focus-within:outline-sky-600", className)}>
      <Languages size={18} aria-hidden="true" />
      <span className="sr-only">{t("Language")}</span>
      <select value={lang} onChange={(e) => setLang(e.target.value)} aria-label={t("Language")}
        className="cursor-pointer appearance-none bg-transparent pr-1 text-sm font-medium outline-none">
        {Object.entries(LANGUAGES).map(([code, l]) => <option key={code} value={code}>{l.label}</option>)}
      </select>
    </label>
  );
}
