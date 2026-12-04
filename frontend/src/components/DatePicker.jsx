import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CalendarDays, ChevronLeft, ChevronRight, X } from "lucide-react";
import { cn } from "../lib/utils";
import { locale, t } from "../lib/i18n";

/** Dates are passed around as "YYYY-MM-DD" strings in local time (never via toISOString, which shifts the day in some zones). */
const pad = (n) => String(n).padStart(2, "0");
export const toIso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const fromIso = (s) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || "");
  return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
};
export const todayIso = () => toIso(new Date());
/** The date `n` years before today, as ISO (for date-of-birth limits). */
export const yearsAgoIso = (n) => { const d = new Date(); d.setFullYear(d.getFullYear() - n); return toIso(d); };
const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

const POP_W = 324;
const SEL = { paddingRight: "1.5rem", backgroundPosition: "right 0.35rem center" };   // tighter than the global select, so "December" fits

/**
 * One calendar for every portal. A trigger that looks like the other form fields opens a themed popover with month and year
 * pickers (so a date of birth is two taps, not fifty clicks back), a day grid, Today and Clear. Fully keyboard operable:
 * arrows move by day or week, PageUp/PageDown by month, Enter picks, Esc closes. `min` / `max` are ISO strings.
 */
export default function DatePicker({ value, onChange, min, max, id, label, placeholder, className, disabled, clearable = true, size = "md", "aria-describedby": describedBy }) {
  const uid = useId();
  const trigger = useRef(null);
  const pop = useRef(null);
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState(null);
  const sel = fromIso(value);
  const minD = fromIso(min);
  const maxD = fromIso(max);
  const [view, setView] = useState(() => sel || clampDate(new Date(), minD, maxD));   // the month on show
  const [focus, setFocus] = useState(null);                                        // the day that has keyboard focus

  const loc = locale();
  const fmtLong = useMemo(() => new Intl.DateTimeFormat(loc, { day: "numeric", month: "short", year: "numeric" }), [loc]);
  const monthNames = useMemo(() => Array.from({ length: 12 }, (_, i) => new Intl.DateTimeFormat(loc, { month: "long" }).format(new Date(2021, i, 1))), [loc]);
  const weekdays = useMemo(() => Array.from({ length: 7 }, (_, i) => new Intl.DateTimeFormat(loc, { weekday: "short" }).format(new Date(2021, 7, 1 + i))), [loc]);   // Sun first (1 Aug 2021 was a Sunday)

  const openIt = () => {
    if (disabled) return;
    const start = sel || clampDate(new Date(), minD, maxD);
    setView(new Date(start.getFullYear(), start.getMonth(), 1));
    setFocus(start);
    setOpen(true);
  };
  const close = useCallback((refocus = true) => { setOpen(false); if (refocus) trigger.current?.focus(); }, []);

  // place the popover under the field, or above it when there is no room; keep it inside the viewport
  const place = useCallback(() => {
    const r = trigger.current?.getBoundingClientRect();
    if (!r) return;
    const h = pop.current?.offsetHeight || 380;
    const below = window.innerHeight - r.bottom, above = r.top;
    const top = below >= h + 8 || below >= above ? Math.min(r.bottom + 6, Math.max(8, window.innerHeight - h - 8)) : Math.max(8, r.top - h - 6);
    const left = Math.min(Math.max(8, r.left), Math.max(8, window.innerWidth - POP_W - 8));
    setPos({ top, left });
  }, []);
  useLayoutEffect(() => { if (open) place(); }, [open, place, view]);
  useEffect(() => {
    if (!open) return;
    const onDown = (e) => { if (!pop.current?.contains(e.target) && !trigger.current?.contains(e.target)) close(false); };
    document.addEventListener("mousedown", onDown);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => { document.removeEventListener("mousedown", onDown); window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [open, place, close]);

  // keep real keyboard focus on the focused day
  useEffect(() => { if (open && focus) pop.current?.querySelector(`[data-day="${toIso(focus)}"]`)?.focus({ preventScroll: true }); }, [open, focus, view]);

  const blocked = (d) => (minD && d < minD) || (maxD && d > maxD);
  const goto = (d) => { const c = clampDate(d, minD, maxD); setFocus(c); setView(new Date(c.getFullYear(), c.getMonth(), 1)); };
  const pick = (d) => { if (blocked(d)) return; onChange(toIso(d)); close(); };

  const onKey = (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); return; }
    if (e.key === "Tab") { close(false); return; }
    if (e.target instanceof HTMLSelectElement) return;   // arrows belong to the month / year lists
    const f = focus || view;
    const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
    if (step) { e.preventDefault(); goto(addDays(f, step)); }
    else if (e.key === "PageUp" || e.key === "PageDown") {
      e.preventDefault();
      const n = (e.key === "PageUp" ? -1 : 1) * (e.shiftKey ? 12 : 1);
      goto(new Date(f.getFullYear(), f.getMonth() + n, Math.min(f.getDate(), 28)));
    } else if (e.key === "Home" || e.key === "End") { e.preventDefault(); goto(addDays(f, e.key === "Home" ? -f.getDay() : 6 - f.getDay())); }
  };

  // years on offer: the allowed range, or a wide default
  const thisYear = new Date().getFullYear();
  const y0 = minD ? minD.getFullYear() : thisYear - 100;
  const y1 = maxD ? maxD.getFullYear() : thisYear + 5;
  const years = useMemo(() => Array.from({ length: y1 - y0 + 1 }, (_, i) => y1 - i), [y0, y1]);

  const first = new Date(view.getFullYear(), view.getMonth(), 1);
  const cells = Array.from({ length: 42 }, (_, i) => addDays(first, i - first.getDay()));
  const prevOk = !minD || new Date(view.getFullYear(), view.getMonth(), 0) >= minD;
  const nextOk = !maxD || new Date(view.getFullYear(), view.getMonth() + 1, 1) <= maxD;
  const shift = (n) => setView(new Date(view.getFullYear(), view.getMonth() + n, 1));
  const today = todayIso();

  return (
    <>
      <div className="relative">
        <button ref={trigger} type="button" id={id} disabled={disabled} onClick={() => (open ? close(false) : openIt())}
          aria-haspopup="dialog" aria-expanded={open} aria-label={label ? `${label}${sel ? `: ${fmtLong.format(sel)}` : ""}` : undefined} aria-describedby={describedBy}
          className={cn("flex w-full items-center gap-2 rounded-lg border bg-white px-3 text-left text-sm outline-none transition focus-visible:border-teal-500 focus-visible:ring-2 focus-visible:ring-teal-100 disabled:cursor-not-allowed disabled:opacity-60",
            size === "sm" ? "h-9" : "h-11", open ? "border-teal-500 ring-2 ring-teal-100" : "border-slate-300 hover:border-teal-500", className)}>
          <CalendarDays size={16} className="shrink-0 text-teal-700" aria-hidden="true" />
          <span className={cn("min-w-0 flex-1 truncate", !sel && "text-slate-500")}>{sel ? fmtLong.format(sel) : placeholder || t("Select a date")}</span>
        </button>
        {clearable && sel && !disabled && (
          <button type="button" onClick={() => { onChange(""); trigger.current?.focus(); }} aria-label={t("Clear date")}
            className="absolute right-1.5 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-800">
            <X size={14} aria-hidden="true" /></button>)}
      </div>

      {open && createPortal(
        <div ref={pop} role="dialog" aria-modal="false" aria-label={label || t("Choose a date")} onKeyDown={onKey}
          style={{ position: "fixed", top: pos?.top ?? -9999, left: pos?.left ?? -9999, width: POP_W, visibility: pos ? "visible" : "hidden" }}
          className="z-[70] rounded-2xl border border-slate-200 bg-white p-3 shadow-2xl shadow-sky-900/20 ring-1 ring-black/[0.04]">
          <div className="mb-2 flex items-center gap-1.5">
            <button type="button" onClick={() => shift(-1)} disabled={!prevOk} aria-label={t("Previous month")} className="flex h-9 w-9 items-center justify-center rounded-lg text-slate-700 hover:bg-teal-50 disabled:opacity-30 disabled:hover:bg-transparent"><ChevronLeft size={18} aria-hidden="true" /></button>
            <select aria-label={t("Month")} style={SEL} value={view.getMonth()} onChange={(e) => setView(new Date(view.getFullYear(), +e.target.value, 1))}
              className="h-9 min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-2 text-sm font-medium">
              {monthNames.map((m, i) => <option key={m} value={i}>{m}</option>)}</select>
            <select aria-label={t("Year")} style={SEL} value={view.getFullYear()} onChange={(e) => setView(new Date(+e.target.value, view.getMonth(), 1))}
              className="h-9 w-[5.25rem] rounded-lg border border-slate-300 bg-white px-2 text-sm font-medium">
              {years.map((y) => <option key={y} value={y}>{y}</option>)}</select>
            <button type="button" onClick={() => shift(1)} disabled={!nextOk} aria-label={t("Next month")} className="flex h-9 w-9 items-center justify-center rounded-lg text-slate-700 hover:bg-teal-50 disabled:opacity-30 disabled:hover:bg-transparent"><ChevronRight size={18} aria-hidden="true" /></button>
          </div>
          <div role="grid" aria-label={`${monthNames[view.getMonth()]} ${view.getFullYear()}`}>
            <div role="row" className="grid grid-cols-7 pb-1">
              {weekdays.map((w, i) => <span key={i} role="columnheader" className="py-1 text-center text-[11px] font-semibold uppercase tracking-wide text-slate-500">{w.slice(0, 2)}</span>)}
            </div>
            <div className="grid grid-cols-7 gap-y-0.5">
              {cells.map((d) => {
                const iso = toIso(d);
                const inMonth = d.getMonth() === view.getMonth();
                const off = blocked(d);
                const chosen = iso === value;
                return (
                  <button key={iso} type="button" role="gridcell" data-day={iso} disabled={off} aria-selected={chosen} aria-current={iso === today ? "date" : undefined}
                    tabIndex={focus && iso === toIso(focus) ? 0 : -1} onClick={() => pick(d)}
                    aria-label={new Intl.DateTimeFormat(loc, { dateStyle: "full" }).format(d)}
                    className={cn("mx-auto flex h-9 w-9 items-center justify-center rounded-full text-sm tabular transition",
                      chosen ? "bg-teal-600 font-semibold text-white shadow-sm"
                        : off ? "cursor-not-allowed text-slate-300"
                        : cn("hover:bg-teal-100", inMonth ? "text-slate-800" : "text-slate-400", iso === today && "font-semibold text-teal-700 ring-1 ring-teal-500/60"))}>
                    {d.getDate()}</button>);
              })}
            </div>
          </div>
          <div className="mt-2 flex items-center justify-between border-t border-slate-200 pt-2">
            <button type="button" onClick={() => { const d = new Date(); if (!blocked(d)) pick(d); else goto(d); }}
              className="rounded-lg px-3 py-1.5 text-sm font-semibold text-teal-700 hover:bg-teal-50">{t("Today")}</button>
            {clearable && <button type="button" onClick={() => { onChange(""); close(); }} className="rounded-lg px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100">{t("Clear")}</button>}
          </div>
        </div>, document.body)}
    </>
  );
}

function clampDate(d, min, max) {
  if (min && d < min) return min;
  if (max && d > max) return max;
  return d;
}
