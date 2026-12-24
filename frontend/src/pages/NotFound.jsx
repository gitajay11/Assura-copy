import { Link } from "react-router-dom";
import { Home, SearchX } from "lucide-react";
import { GlassBackdrop } from "../components/GlassNav";
import { t } from "../lib/i18n";

export default function NotFound() {
  return (
    <main className="relative flex min-h-screen flex-col items-center justify-center gap-4 px-4 text-center">
      <GlassBackdrop />
      <SearchX size={48} className="text-teal-600" aria-hidden="true" />
      <h1 className="text-3xl font-bold text-slate-900">{t("Page not found")}</h1>
      <p className="max-w-md text-slate-600">{t("The page you are looking for does not exist or has moved.")}</p>
      <div className="flex flex-wrap justify-center gap-3">
        <Link to="/" className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#0f766e] px-4 text-sm font-semibold text-white hover:bg-[#115e59]"><Home size={16} aria-hidden="true" />{t("Go to the home page")}</Link>
        <Link to="/track" className="inline-flex min-h-11 items-center rounded-lg px-4 text-sm font-semibold text-teal-700 ring-1 ring-inset ring-teal-300">{t("Track a claim")}</Link>
      </div>
    </main>
  );
}
