import { useEffect, useRef, useState } from "react";
import { Check } from "lucide-react";
import { LANGUAGES, t, useLang } from "../lib/i18n";
import { cn } from "../lib/utils";

/** Picks the display language for every portal. The choice is remembered in this browser. */
export default function LanguageSwitcher({ className }) {
  const { lang, setLang } = useLang();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const root = useRef(null);
  const items = useRef([]);
  const codes = Object.keys(LANGUAGES);

  useEffect(() => {
    if (!open) return;
    const away = (e) => { if (!root.current?.contains(e.target)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);

  useEffect(() => { if (open) items.current[active]?.focus(); }, [open, active]);

  const show = () => { setActive(Math.max(0, codes.indexOf(lang))); setOpen(true); };
  const choose = (code) => { setOpen(false); if (code !== lang) setLang(code); root.current?.querySelector("button")?.focus(); };

  const onKey = (e) => {
    if (e.key === "Escape") { e.preventDefault(); setOpen(false); root.current?.querySelector("button")?.focus(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => (i + 1) % codes.length); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => (i - 1 + codes.length) % codes.length); }
    else if (e.key === "Home") { e.preventDefault(); setActive(0); }
    else if (e.key === "End") { e.preventDefault(); setActive(codes.length - 1); }
    else if (e.key === "Tab") setOpen(false);
  };

  return (
    <div ref={root} className={cn("relative shrink-0", className)} onKeyDown={open ? onKey : undefined}>
      <button type="button" aria-haspopup="menu" aria-expanded={open} aria-label={`${t("Language")}: ${LANGUAGES[lang].label}`} title={t("Language")}
        onClick={() => (open ? setOpen(false) : show())}
        className={cn("group flex h-10 items-center gap-2 rounded-full border border-slate-200 bg-slate-50 pl-1.5 pr-2.5 text-slate-700 transition hover:border-sky-400 hover:bg-white hover:text-slate-900 focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-sky-600",
          open && "border-sky-500 bg-white text-slate-900")}>
        <span aria-hidden="true" className="relative flex h-7 w-9 items-center justify-center rounded-full bg-sky-600 text-white shadow-sm">
          <span className="text-[15px] font-bold leading-none">அ</span>
          <span className="ml-px text-[11px] font-bold leading-none opacity-90">A</span>
        </span>
        <span className="hidden text-sm font-semibold sm:inline">{LANGUAGES[lang].label}</span>
        <svg aria-hidden="true" viewBox="0 0 20 20" className={cn("h-4 w-4 text-slate-500 transition-transform duration-200", open && "rotate-180")} fill="currentColor"><path d="M5.5 7.5 10 12l4.5-4.5-1-1L10 10 6.5 6.5z" /></svg>
      </button>
      {open && (
        <div className="absolute right-0 top-full z-50 mt-2 w-60 max-[359px]:-right-12 origin-top-right animate-[langpop_.14s_ease-out] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl">
          <p className="border-b border-slate-100 px-4 py-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{t("Language")}</p>
          <ul role="menu" aria-label={t("Language")} className="p-1.5">
            {codes.map((code, i) => (
              <li key={code} role="none">
                <button ref={(el) => (items.current[i] = el)} type="button" role="menuitemradio" aria-checked={code === lang} tabIndex={i === active ? 0 : -1}
                  onClick={() => choose(code)} onMouseEnter={() => setActive(i)}
                  className={cn("flex w-full items-center gap-3 rounded-xl px-3 py-2 text-left outline-none transition",
                    i === active ? "bg-slate-100" : "", code === lang && "bg-sky-50")}>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[15px] font-semibold leading-tight text-slate-900">{LANGUAGES[code].label}</span>
                    <span className="block text-xs text-slate-500">{code === "en" ? t("Default") : LANGUAGES[code].name}</span>
                  </span>
                  {code === lang && <Check size={18} aria-hidden="true" className="shrink-0 text-sky-600" />}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
