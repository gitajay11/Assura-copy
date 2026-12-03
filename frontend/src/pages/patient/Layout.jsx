import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useNavigate } from "react-router-dom";
import PortalMark from "../../components/PortalMark";
import { LayoutDashboard, LogOut, Search } from "lucide-react";
import { patientAuth } from "../../lib/api";
import ThemeToggle from "../../components/ThemeToggle";
import { cn } from "../../lib/utils";
import { t } from "../../lib/i18n";

const link = ({ isActive }) =>
  cn("flex min-h-10 items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition", isActive ? "bg-teal-50 text-teal-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900");

/** Patient portal shell: requires a patient sign-in. */
export default function PatientLayout() {
  const nav = useNavigate();
  const [a, setA] = useState(patientAuth.get());

  useEffect(() => {
    const lost = (e) => {
      if (e.detail?.role !== "patient") return;
      setA(null);
      nav("/patient/login", { replace: true });
    };
    window.addEventListener("assura-auth-lost", lost);
    return () => window.removeEventListener("assura-auth-lost", lost);
  }, [nav]);

  if (!a?.token) return <Navigate to="/patient/login" replace />;
  const signOut = () => { patientAuth.clear(); setA(null); nav("/patient/login", { replace: true }); };

  return (
    <div className="min-h-screen bg-gradient-to-b from-teal-50/60 to-slate-50">
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 shadow-[0_1px_0_rgba(15,42,67,0.03)] backdrop-blur">
        <div className="mx-auto flex h-14 max-w-5xl items-center justify-between gap-3 px-4">
          <Link to="/patient" className="flex items-center gap-2 font-bold text-teal-700"><PortalMark portal="patient" />{t(" Assura ")}<span className="hidden text-xs font-normal text-slate-500 sm:inline">{t("Patient portal")}</span></Link>
          <nav aria-label={t("Primary")} className="flex items-center gap-1">
            <NavLink to="/patient" end className={link}><LayoutDashboard size={15} /> <span className="hidden sm:inline">{t("Dashboard")}</span></NavLink>
            {/* the existing track-a-claim page (policy number + date of birth) */}
            <NavLink to="/track" className={link}><Search size={15} /> <span className="hidden sm:inline">{t("Track my claim")}</span></NavLink>
            <span className="mx-2 hidden h-5 w-px bg-slate-200 sm:block" />
            <span className="hidden max-w-40 truncate text-xs text-slate-500 md:inline">{a.name}</span>
            <ThemeToggle />
            <button title={t("Sign out")} aria-label={t("Sign out")} onClick={signOut} className="ml-1 rounded-lg p-2.5 text-slate-500 hover:bg-red-50 hover:text-red-600"><LogOut size={17} aria-hidden="true" /></button>
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto max-w-5xl px-4 py-6 outline-none fade-up"><Outlet /></main>
    </div>
  );
}
