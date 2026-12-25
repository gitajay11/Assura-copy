import { Link } from "react-router-dom";
import { t } from "../lib/i18n";

const LINKS = [["/hospital", "Hospital portal"], ["/patient", "Patient portal"], ["/console", "Insurer console"], ["/track", "Track a claim"], ["/privacy", "Privacy"], ["/terms", "Terms"]];

/** The foot of the public pages. */
export default function SiteFooter() {
  return (
    <footer className="border-t border-slate-200 bg-white/70">
      <div className="mx-auto flex max-w-[1440px] flex-col gap-4 px-4 py-8 sm:px-6 lg:flex-row lg:items-center lg:justify-between lg:px-8">
        <p className="text-sm text-slate-600"><b className="text-slate-900">Assura</b> · {t("A demonstration with made-up data. It does not sell insurance.")}</p>
        <nav aria-label={t("Footer")} className="flex flex-wrap gap-x-5">
          {LINKS.map(([to, name]) => <Link key={to} to={to} className="inline-flex min-h-10 items-center text-sm text-slate-700 underline-offset-2 hover:text-teal-700 hover:underline">{t(name)}</Link>)}
        </nav>
      </div>
    </footer>
  );
}
