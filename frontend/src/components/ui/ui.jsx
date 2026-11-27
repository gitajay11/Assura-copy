// Small shadcn-style primitives (cva + tailwind-merge), kept in one file for speed.
import { cva } from "class-variance-authority";
import { cn } from "../../lib/utils";

const button = cva(
  "inline-flex items-center justify-center gap-2 rounded-lg text-sm font-medium transition disabled:opacity-50 disabled:pointer-events-none cursor-pointer",
  {
    variants: {
      variant: {
        default: "bg-teal-600 text-white hover:bg-teal-700",
        outline: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50",
        danger: "bg-red-600 text-white hover:bg-red-700",
        warn: "bg-amber-500 text-white hover:bg-amber-600",
        ghost: "text-slate-600 hover:bg-slate-100",
      },
      size: { default: "h-9 px-4", sm: "h-8 px-3 text-xs", lg: "h-11 px-6 text-base" },
    },
    defaultVariants: { variant: "default", size: "default" },
  }
);
export const Button = ({ className, variant, size, ...p }) => (
  <button className={cn(button({ variant, size }), className)} {...p} />
);

export const Card = ({ className, ...p }) => (
  <div className={cn("rounded-xl border border-slate-200 bg-white shadow-sm", className)} {...p} />
);
export const CardHeader = ({ title, right, className }) => (
  <div className={cn("flex items-center justify-between border-b border-slate-100 px-5 py-3", className)}>
    <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{title}</h2>
    {right}
  </div>
);
export const CardBody = ({ className, ...p }) => <div className={cn("p-5", className)} {...p} />;

const TONES = {
  slate: "bg-slate-100 text-slate-700",
  teal: "bg-teal-50 text-teal-700 ring-teal-200",
  green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200",
  red: "bg-red-50 text-red-700 ring-red-200",
  blue: "bg-sky-50 text-sky-700 ring-sky-200",
  orange: "bg-orange-50 text-orange-700 ring-orange-200",
};
export const Badge = ({ tone = "slate", className, ...p }) => (
  <span
    className={cn("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ring-transparent", TONES[tone], className)}
    {...p}
  />
);

export const Input = ({ className, ...p }) => (
  <input
    className={cn("h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100", className)}
    {...p}
  />
);
export const Textarea = ({ className, ...p }) => (
  <textarea
    className={cn("w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100", className)}
    {...p}
  />
);
