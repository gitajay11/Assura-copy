import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CalendarDays, ChevronDown, ChevronLeft, ChevronRight, X } from "lucide-react";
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
// ---- typed entry: DD/MM/YYYY
const toText = (iso) => { const d = fromIso(iso); return d ? `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}` : ""; };

/** Keeps what is typed in DD/MM/YYYY shape: adds the slashes, pads "8/" to "08/", and accepts a pasted 1990-03-08. */
function mask(raw, prev) {
  if (fromIso(raw.trim())) return toText(raw.trim());
  const parts = [""];
  for (const ch of raw) {
    const i = parts.length - 1;
    if (/\d/.test(ch)) {
      if (i < 2 && parts[i].length === 2) parts.push(ch);
      else if (i < 2 || parts[i].length < 4) parts[i] += ch;
    } else if (/[/. -]/.test(ch) && i < 2 && parts[i]) {
      parts[i] = parts[i].padStart(2, "0");
      parts.push("");
    }
  }
  const i = parts.length - 1;
  if (raw.length > prev.length && i < 2 && parts[i].length === 2) parts.push("");   // typing forward: move on to the next part
  return parts.join("/");
}

/** The date for a complete DD/MM/YYYY, or null if incomplete or not a real day (31/02 is refused). */
function parseText(s) {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(s);
  if (!m) return null;
  const d = new Date(+m[3], +m[2] - 1, +m[1]);
  return d.getDate() === +m[1] && d.getMonth() === +m[2] - 1 && d.getFullYear() === +m[3] ? d : null;
}

const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

const POP_W = 324;
const HEAD = "flex h-9 items-center justify-center gap-1 rounded-lg px-2.5 text-sm font-semibold transition hover:bg-teal-50";
const CHOICE = "rounded-lg text-sm transition disabled:cursor-not-allowed disabled:opacity-35";
const chosenCls = (on) => (on ? "bg-teal-600 font-semibold text-white shadow-sm" : "text-slate-800 enabled:hover:bg-teal-100");

/**
 * One date field for every portal: type the date as DD/MM/YYYY, or press the calendar button for a themed popover. Tapping the month or the year in its header
 * opens a grid of choices (so a date of birth is year, month, day: three taps), a day grid, Today and Clear. Fully keyboard operable:
 * arrows move by day or week, PageUp/PageDown by month, Enter picks, Esc closes. `min` / `max` are ISO strings.
 */
export default function DatePicker({ value, onChange, min, max, id, label, placeholder, className, disabled, clearable = true, size = "md", "aria-describedby": describedBy }) {
  const uid = useId();
  const trigger = useRef(null);
  const pop = useRef(null);
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState("days");   // "days" | "months" | "years": what the popover is showing
  const [pos, setPos] = useState(null);
  const box = useRef(null);
  const sel = fromIso(value);
  const [text, setText] = useState(() => toText(value));
  const [problem, setProblem] = useState("");
  const sent = useRef(value || "");   // what typing last reported, so a half-typed date is not wiped by our own update
  useEffect(() => {
    if ((value || "") === sent.current) return;
    sent.current = value || "";
    setText(toText(value));
    setProblem("");
  }, [value]);
  const minD = fromIso(min);
  const maxD = fromIso(max);
  const [view, setView] = useState(() => sel || clampDate(new Date(), minD, maxD));   // the month on show
  const [focus, setFocus] = useState(null);                                        // the day that has keyboard focus

  const loc = locale();
  const monthNames = useMemo(() => Array.from({ length: 12 }, (_, i) => new Intl.DateTimeFormat(loc, { month: "long" }).format(new Date(2021, i, 1))), [loc]);
  const weekdays = useMemo(() => Array.from({ length: 7 }, (_, i) => new Intl.DateTimeFormat(loc, { weekday: "short" }).format(new Date(2021, 7, 1 + i))), [loc]);   // Sun first (1 Aug 2021 was a Sunday)

  const openIt = () => {
    if (disabled) return;
    const start = sel || clampDate(new Date(), minD, maxD);
    setView(new Date(start.getFullYear(), start.getMonth(), 1));
    setFocus(start);
    setMode("days");
    setOpen(true);
  };
  const close = useCallback((refocus = true) => { setOpen(false); if (refocus) trigger.current?.focus(); }, []);

  // place the popover under the field, or above it when there is no room; keep it inside the viewport
  const place = useCallback(() => {
    const r = box.current?.getBoundingClientRect();
    if (!r) return;
    const h = pop.current?.offsetHeight || 380;
    const below = window.innerHeight - r.bottom, above = r.top;
    const top = below >= h + 8 || below >= above ? Math.min(r.bottom + 6, Math.max(8, window.innerHeight - h - 8)) : Math.max(8, r.top - h - 6);
    const left = Math.min(Math.max(8, r.left), Math.max(8, window.innerWidth - POP_W - 8));
    setPos({ top, left });
  }, []);
  useLayoutEffect(() => { if (open) place(); }, [open, place, view, mode]);
  useEffect(() => {
    if (!open) return;
    const onDown = (e) => { if (!pop.current?.contains(e.target) && !box.current?.contains(e.target)) close(false); };
    document.addEventListener("mousedown", onDown);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => { document.removeEventListener("mousedown", onDown); window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [open, place, close]);

  // keep real keyboard focus on the focused day, or on the current month / year in those grids (scrolled into view)
  useEffect(() => {
    if (!open || !pos) return;
    if (mode === "days") { if (focus) pop.current?.querySelector(`[data-day="${toIso(focus)}"]`)?.focus({ preventScroll: true }); return; }
    const on = pop.current?.querySelector('[data-choice][aria-pressed="true"]');
    if (!on) return;
    const list = on.parentElement;
    list.scrollTop = on.offsetTop - list.clientHeight / 2 + on.offsetHeight / 2;
    on.focus({ preventScroll: true });
  }, [open, focus, mode, !pos]);

  const blocked = (d) => (minD && d < minD) || (maxD && d > maxD);
  const goto = (d) => { const c = clampDate(d, minD, maxD); setFocus(c); setView(new Date(c.getFullYear(), c.getMonth(), 1)); };
  const emit = (iso) => { sent.current = iso; onChange(iso); };
  const set = (iso) => { setText(toText(iso)); setProblem(""); emit(iso); };
  const pick = (d) => { if (blocked(d)) return; set(toIso(d)); close(); };

  const onType = (e) => {
    const next = mask(e.target.value, text);
    setText(next);
    const d = parseText(next);
    const bad = next.length === 10 && (!d ? t("Enter a valid date (DD/MM/YYYY)") : blocked(d) ? t("That date is outside the allowed range") : "");
    setProblem(bad || "");
    emit(d && !blocked(d) ? toIso(d) : "");
  };

  const onKey = (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); if (mode === "days") close(); else setMode("days"); return; }
    if (e.key === "Tab") {     // keep focus inside the popover; Esc leaves it
      const all = [...pop.current.querySelectorAll('button:not(:disabled):not([tabindex="-1"])')];
      const i = all.indexOf(document.activeElement);
      e.preventDefault();
      all[(i + (e.shiftKey ? -1 : 1) + all.length) % all.length]?.focus();
      return;
    }
    if (mode !== "days") {     // arrows move around the month / year grid
      const cols = mode === "months" ? 3 : 4;
      const by = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -cols, ArrowDown: cols }[e.key];
      const all = [...pop.current.querySelectorAll("[data-choice]")];
      const i = all.indexOf(document.activeElement);
      if (by && i >= 0) { e.preventDefault(); all[i + by]?.focus(); }
      return;
    }
    if (e.target.closest("[data-head]")) return;   // Enter / arrows on the header buttons are not day moves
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
  const years = useMemo(() => Array.from({ length: y1 - y0 + 1 }, (_, i) => y0 + i), [y0, y1]);
  const monthOff = (m) => (minD && new Date(view.getFullYear(), m + 1, 0) < minD) || (maxD && new Date(view.getFullYear(), m, 1) > maxD);
  const chooseYear = (y) => { const d = clampDate(new Date(y, view.getMonth(), 1), minD && new Date(minD.getFullYear(), minD.getMonth(), 1), maxD); setView(new Date(y, d.getMonth(), 1)); setMode("months"); };
  const chooseMonth = (m) => { const first = new Date(view.getFullYear(), m, 1); setView(first); setFocus(clampDate(first, minD, maxD)); setMode("days"); };

  const first = new Date(view.getFullYear(), view.getMonth(), 1);
  const cells = Array.from({ length: 42 }, (_, i) => addDays(first, i - first.getDay()));
  const prevOk = !minD || new Date(view.getFullYear(), view.getMonth(), 0) >= minD;
  const nextOk = !maxD || new Date(view.getFullYear(), view.getMonth() + 1, 1) <= maxD;
  const shift = (n) => setView(new Date(view.getFullYear(), view.getMonth() + n, 1));
  const today = todayIso();

  return (
    <>
      <div>
        <div ref={box} className={cn("flex w-full items-center gap-1 rounded-lg border bg-white pl-1 pr-1.5 text-sm transition focus-within:border-teal-500 focus-within:ring-2 focus-within:ring-teal-100",
          disabled && "opacity-60", size === "sm" ? "h-9" : "h-11",
          problem ? "border-red-500" : open ? "border-teal-500 ring-2 ring-teal-100" : "border-slate-300 hover:border-teal-500", className)}>
          <button ref={trigger} type="button" disabled={disabled} onClick={() => (open ? close(false) : openIt())}
            aria-haspopup="dialog" aria-expanded={open} aria-label={t("Open calendar")}
            className="flex h-7 w-8 shrink-0 items-center justify-center rounded-md text-teal-700 hover:bg-teal-50 disabled:cursor-not-allowed">
            <CalendarDays size={16} aria-hidden="true" />
          </button>
          <input id={id} type="text" inputMode="numeric" autoComplete="off" disabled={disabled} value={text} onChange={onType}
            onBlur={() => { if (text && text.length < 10) setProblem(t("Enter a valid date (DD/MM/YYYY)")); }}
            onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); openIt(); } }}
            placeholder={size === "sm" && placeholder ? placeholder : "DD/MM/YYYY"}
            aria-label={label} aria-invalid={!!problem} aria-describedby={[describedBy, problem && `${uid}-err`].filter(Boolean).join(" ") || undefined}
            className="tabular min-w-0 flex-1 bg-transparent !outline-none !shadow-none placeholder:text-slate-500 disabled:cursor-not-allowed" />
          {clearable && text && !disabled && (
            <button type="button" onClick={() => { set(""); trigger.current?.focus(); }} aria-label={t("Clear date")}
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-800">
              <X size={14} aria-hidden="true" /></button>)}
        </div>
        {problem && <p id={`${uid}-err`} role="alert" className="mt-1 text-xs text-red-700">{problem}</p>}
      </div>

      {open && createPortal(
        <div ref={pop} role="dialog" aria-modal="false" aria-label={label || t("Choose a date")} onKeyDown={onKey}
          style={{ position: "fixed", top: pos?.top ?? -9999, left: pos?.left ?? -9999, width: POP_W, visibility: pos ? "visible" : "hidden" }}
          className="z-[70] rounded-2xl border border-slate-200 bg-white p-3 shadow-2xl shadow-sky-900/20 ring-1 ring-black/[0.04]">
          <div data-head className="mb-2 flex items-center gap-1">
            <button type="button" onClick={() => shift(-1)} disabled={!prevOk || mode !== "days"} aria-label={t("Previous month")} className="flex h-9 w-9 items-center justify-center rounded-lg text-slate-700 hover:bg-teal-50 disabled:opacity-30 disabled:hover:bg-transparent"><ChevronLeft size={18} aria-hidden="true" /></button>
            <div className="flex flex-1 items-center justify-center gap-1">
              <button type="button" onClick={() => setMode(mode === "months" ? "days" : "months")} aria-expanded={mode === "months"} aria-label={`${t("Month")}: ${monthNames[view.getMonth()]}`}
                className={cn(HEAD, mode === "months" ? "bg-teal-50 text-teal-700" : "text-slate-900")}>
                {monthNames[view.getMonth()]}<ChevronDown size={14} className={cn("transition", mode === "months" && "rotate-180")} aria-hidden="true" /></button>
              <button type="button" onClick={() => setMode(mode === "years" ? "days" : "years")} aria-expanded={mode === "years"} aria-label={`${t("Year")}: ${view.getFullYear()}`}
                className={cn(HEAD, "tabular", mode === "years" ? "bg-teal-50 text-teal-700" : "text-slate-900")}>
                {view.getFullYear()}<ChevronDown size={14} className={cn("transition", mode === "years" && "rotate-180")} aria-hidden="true" /></button>
            </div>
            <button type="button" onClick={() => shift(1)} disabled={!nextOk || mode !== "days"} aria-label={t("Next month")} className="flex h-9 w-9 items-center justify-center rounded-lg text-slate-700 hover:bg-teal-50 disabled:opacity-30 disabled:hover:bg-transparent"><ChevronRight size={18} aria-hidden="true" /></button>
          </div>
          {mode === "months" && (
            <div role="group" aria-label={t("Month")} className="grid h-[17rem] grid-cols-3 gap-1.5">
              {monthNames.map((m, i) => (
                <button key={m} type="button" data-choice disabled={monthOff(i)} aria-pressed={i === view.getMonth()} onClick={() => chooseMonth(i)}
                  className={cn(CHOICE, "min-w-0 truncate px-1", chosenCls(i === view.getMonth()))}>{m}</button>))}
            </div>)}
          {mode === "years" && (
            <div role="group" aria-label={t("Year")} className="relative grid h-[17rem] grid-cols-4 content-start gap-1.5 overflow-y-auto overscroll-contain pr-1">
              {years.map((y) => (
                <button key={y} type="button" data-choice aria-pressed={y === view.getFullYear()} onClick={() => chooseYear(y)}
                  className={cn(CHOICE, "tabular h-10", chosenCls(y === view.getFullYear()))}>{y}</button>))}
            </div>)}
          {mode === "days" && (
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
          )}
          <div className="mt-2 flex items-center justify-between border-t border-slate-200 pt-2">
            <button type="button" onClick={() => { const d = new Date(); if (!blocked(d)) pick(d); else goto(d); }}
              className="rounded-lg px-3 py-1.5 text-sm font-semibold text-teal-700 hover:bg-teal-50">{t("Today")}</button>
            {clearable && <button type="button" onClick={() => { set(""); close(); }} className="rounded-lg px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100">{t("Clear")}</button>}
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
