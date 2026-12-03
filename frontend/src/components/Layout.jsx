import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import PortalMark from "./PortalMark";
import { LayoutList, LogOut, Repeat } from "lucide-react";
import { insurerAuth } from "../lib/api";
import ThemeToggle from "./ThemeToggle";
import { cn } from "../lib/utils";
import { t } from "../lib/i18n";

const link = ({ isActive }) =>
  cn("flex min-h-10 items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition", isActive ? "bg-teal-50 text-teal-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900");

/** Insurer console shell: requires an insurer sign-in and shows which provider is signed in. */
export default function Layout() {
  const nav = useNavigate();
  const wide = useLocation().pathname.startsWith("/claims/");   // the review workspace uses the full screen width
  const [a, setA] = useState(insurerAuth.get());

  // an expired or rejected token anywhere in the console returns the user to the console sign-in page
  useEffect(() => {
    const lost = (e) => {
      if (e.detail?.role !== "insurer") return;
      setA(null);
      nav("/console/login", { replace: true });
    };
    window.addEventListener("assura-auth-lost", lost);
    return () => window.removeEventListener("assura-auth-lost", lost);
  }, [nav]);

  if (!a?.token) return <Navigate to="/console/login" replace />;
  const signOut = () => { insurerAuth.clear(); setA(null); nav("/console/login", { replace: true }); };

  return (
    <div className="min-h-screen">
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 shadow-[0_1px_0_rgba(15,42,67,0.03)] backdrop-blur">
        <div className={cn("mx-auto flex h-14 items-center justify-between gap-3 px-4", wide ? "max-w-[110rem]" : "max-w-6xl")}>
          <Link to="/console" className="flex min-w-0 items-center gap-2 font-bold text-teal-700">
            <PortalMark portal="insurer" />
            <span className="truncate">{a.provider_name}</span>
            <span className="hidden text-xs font-normal text-slate-500 sm:inline">{t("Insurer console")}</span>
          </Link>
          <nav aria-label={t("Primary")} className="flex shrink-0 items-center gap-1">
            <NavLink to="/console" end className={link}><LayoutList size={15} /> <span className="hidden sm:inline">{t("Review queue")}</span></NavLink>
            <NavLink to="/" end className={link}><Repeat size={15} /> <span className="hidden sm:inline">{t("Switch portal")}</span></NavLink>
            <span className="mx-2 hidden h-5 w-px bg-slate-200 sm:block" />
            <span className="hidden text-xs text-slate-500 md:inline">{a.login_id}</span>
            <ThemeToggle />
            <button title={t("Sign out")} aria-label={t("Sign out")} onClick={signOut} className="ml-1 rounded-lg p-2.5 text-slate-500 hover:bg-red-50 hover:text-red-600"><LogOut size={17} aria-hidden="true" /></button>
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1} className={cn("mx-auto px-4 outline-none fade-up", wide ? "max-w-[110rem] py-3" : "max-w-6xl py-6")}><Outlet /></main>
    </div>
  );
}
