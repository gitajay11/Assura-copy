import { useEffect, useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { cn } from "../lib/utils";

/** Link style for the floating glass bar (use as a NavLink className). */
export const glassLink = ({ isActive }) =>
  cn("flex min-h-10 items-center gap-1.5 whitespace-nowrap rounded-xl px-3.5 py-2 text-sm font-medium transition",
    isActive ? "bg-white/70 text-teal-700 shadow-sm ring-1 ring-white/60" : "text-slate-700 hover:bg-white/50 hover:text-slate-900");

/** A portal's page links inside the top bar. On phones they are not there: see BottomNav. */
export const TopLinks = ({ items }) => items.map(({ to, icon: Icon, label, end, iconOnly }) => (
  <NavLink key={to} to={to} end={end} title={label} className={(s) => cn(glassLink(s), "hidden sm:flex max-xl:px-2.5")}><Icon size={15} aria-hidden="true" /> <span className={iconOnly ? "sr-only" : "max-xl:sr-only"}>{label}</span></NavLink>
));

/** The same links on a phone: a frosted bar floating above the bottom edge, where the thumb reaches. Render it outside GlassHeader. */
export function BottomNav({ items, label }) {
  return (
    <nav aria-label={label} className="fixed inset-x-3 bottom-[calc(0.75rem+env(safe-area-inset-bottom))] z-30 mx-auto flex max-w-md gap-1 rounded-[1.75rem] border border-white/60 bg-white/65 p-1.5 shadow-[0_12px_36px_rgba(3,105,161,0.25)] ring-1 ring-black/[0.04] backdrop-blur-xl backdrop-saturate-150 sm:hidden">
      {items.map(({ to, icon: Icon, label: text, end }) => (
        <NavLink key={to} to={to} end={end} className={({ isActive }) => cn("flex min-h-14 min-w-0 flex-1 flex-col items-center justify-center gap-1 rounded-[1.4rem] px-0.5 py-1 text-center text-[10px] font-medium leading-tight transition [html:not([lang=en])_&]:text-[9px]",
          isActive ? "bg-teal-600 text-white shadow-md shadow-sky-900/25" : "text-slate-700 hover:bg-white/60")}>
          <Icon size={19} aria-hidden="true" /><span className="line-clamp-2 max-w-full break-words">{text}</span>
        </NavLink>
      ))}
    </nav>
  );
}

/** Soft colour behind the page, so the frosted bar has something to blur. Put it first inside a `relative` shell. */
export function GlassBackdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 bg-gradient-to-b from-teal-50 to-slate-50">
      <div className="absolute -left-24 top-10 h-[28rem] w-[28rem] rounded-full bg-teal-300/35 blur-3xl" />
      <div className="absolute right-[-6rem] top-[22rem] h-[32rem] w-[32rem] rounded-full bg-sky-300/30 blur-3xl" />
      <div className="absolute bottom-[-8rem] left-1/3 h-[26rem] w-[26rem] rounded-full bg-emerald-200/30 blur-3xl" />
    </div>
  );
}

/** The floating bar: fixed near the top, rounded, frosted. `max` is the Tailwind max-width of its inner row. */
export function GlassHeader({ max = "max-w-[1440px]", children }) {
  const [raised, setRaised] = useState(false);
  useEffect(() => {
    const onScroll = () => setRaised(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return (
    <header className="fixed inset-x-0 top-3 z-30 px-3 sm:px-6">
      <div className={cn("mx-auto flex h-14 items-center justify-between gap-3 rounded-2xl border border-white/60 bg-white/45 px-3 backdrop-blur-xl backdrop-saturate-150 ring-1 ring-black/[0.03] transition-shadow duration-300 sm:px-4", max,
        raised ? "shadow-[0_12px_40px_rgba(3,105,161,0.18)]" : "shadow-[0_6px_24px_rgba(3,105,161,0.08)]")}>
        {children}
      </div>
    </header>
  );
}

/** The "back" button used on every inner page: a small frosted pill with an arrow, pointing at the parent page. */
export function BackLink({ to, children, className }) {
  return (
    <Link to={to} className={cn("inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-white/60 bg-white/55 px-3.5 text-sm font-medium text-slate-700 shadow-sm backdrop-blur-md transition hover:bg-white/80 hover:text-teal-700", className)}>
      <ArrowLeft size={15} aria-hidden="true" />{children}
    </Link>
  );
}
