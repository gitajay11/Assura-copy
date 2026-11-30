// Small shadcn-style primitives (cva + tailwind-merge), kept in one file for speed.
import { cva } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { cn } from "../../lib/utils";

const button = cva(
  "inline-flex items-center justify-center gap-2 rounded-lg text-sm font-medium transition duration-150 active:scale-[0.98] disabled:opacity-50 disabled:pointer-events-none cursor-pointer select-none",
  {
    variants: {
      variant: {
        default: "bg-teal-600 text-white shadow-sm hover:bg-[#075985]",
        outline: "border border-slate-300 bg-white text-slate-700 hover:border-slate-400 hover:bg-slate-50",
        danger: "bg-red-600 text-white shadow-sm hover:bg-[#b91c1c]",
        warn: "bg-amber-500 text-[#1c1917] shadow-sm hover:bg-amber-600",
        ghost: "text-slate-600 hover:bg-slate-100",
      },
      // default is 40px tall, large is 48px: comfortable touch targets
      size: { default: "h-10 px-4", sm: "h-9 px-3 text-xs", lg: "h-12 px-6 text-base" },
    },
    defaultVariants: { variant: "default", size: "default" },
  }
);
/** `loading` shows a spinner, disables the button and announces busy state to assistive tech. */
export const Button = ({ className, variant, size, loading, children, disabled, ...p }) => (
  <button className={cn(button({ variant, size }), className)} disabled={disabled || loading} aria-busy={loading || undefined} {...p}>
    {loading && <Loader2 size={16} className="animate-spin" aria-hidden="true" />}
    {children}
  </button>
);

export const Card = ({ className, ...p }) => (
  <div className={cn("rounded-xl border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,42,67,0.05)]", className)} {...p} />
);
export const CardHeader = ({ title, right, className }) => (
  <div className={cn("flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3", className)}>
    <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-600">{title}</h2>
    {right}
  </div>
);
export const CardBody = ({ className, ...p }) => <div className={cn("p-5", className)} {...p} />;

const TONES = {
  slate: "bg-slate-100 text-slate-700 ring-slate-200",
  teal: "bg-teal-50 text-teal-700 ring-teal-200",
  green: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  amber: "bg-amber-50 text-amber-900 ring-amber-300",
  red: "bg-red-50 text-red-700 ring-red-200",
  blue: "bg-sky-50 text-sky-800 ring-sky-200",
  orange: "bg-orange-50 text-orange-800 ring-orange-200",
};
const DOTS = {
  slate: "bg-slate-400", teal: "bg-teal-500", green: "bg-emerald-500", amber: "bg-amber-500",
  red: "bg-red-500", blue: "bg-sky-500", orange: "bg-orange-500",
};
/** A coloured dot sits beside the text so status never relies on colour alone. */
export const Badge = ({ tone = "slate", className, children, ...p }) => (
  <span
    className={cn("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset", TONES[tone], className)}
    {...p}
  >
    <span className={cn("h-1.5 w-1.5 rounded-full", DOTS[tone])} aria-hidden="true" />
    {children}
  </span>
);

const fieldBase = "w-full rounded-lg border border-slate-300 bg-white text-sm text-slate-900 placeholder:text-slate-500 outline-none transition hover:border-slate-400 focus:border-teal-500 focus:ring-2 focus:ring-teal-100 disabled:bg-slate-50 disabled:text-slate-500";
export const Input = ({ className, ...p }) => <input className={cn(fieldBase, "h-10 px-3", className)} {...p} />;
export const Textarea = ({ className, ...p }) => <textarea className={cn(fieldBase, "px-3 py-2", className)} {...p} />;
