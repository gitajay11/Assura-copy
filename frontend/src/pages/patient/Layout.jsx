import { useEffect, useState } from "react";
import { GlassBackdrop, GlassHeader, glassLink as link } from "../../components/GlassNav";
import { Link, Navigate, NavLink, Outlet, useNavigate } from "react-router-dom";
import PortalMark from "../../components/PortalMark";
import { LayoutDashboard, LogOut, Repeat, Search, ShieldPlus } from "lucide-react";
import { patientAuth } from "../../lib/api";
import ThemeToggle from "../../components/ThemeToggle";
import { t } from "../../lib/i18n";

/** Patient portal shell: requires a patient sign-in. A floating glass bar sits over soft colour, so the page scrolls behind it. */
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
    <div className="relative min-h-screen overflow-x-clip">
      <GlassBackdrop />
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <GlassHeader>
        <Link to="/patient" className="flex items-center gap-2 font-bold text-teal-700"><PortalMark portal="patient" />{t(" Assura ")}<span className="hidden text-xs font-normal text-slate-600 sm:inline">{t("Patient portal")}</span></Link>
        <nav aria-label={t("Primary")} className="flex items-center gap-1">
          <NavLink to="/patient" end className={link}><LayoutDashboard size={15} /> <span className="hidden sm:inline">{t("Dashboard")}</span></NavLink>
          <NavLink to="/patient/buy" className={link}><ShieldPlus size={15} /> <span className="hidden sm:inline">{t("Buy a policy")}</span></NavLink>
          {/* the existing track-a-claim page (policy number + date of birth) */}
          <NavLink to="/track" className={link}><Search size={15} /> <span className="hidden sm:inline">{t("Track my claim")}</span></NavLink>
          <NavLink to="/" end className={link}><Repeat size={15} /> <span className="hidden sm:inline">{t("Switch portal")}</span></NavLink>
          <span className="mx-2 hidden h-5 w-px bg-slate-300/70 sm:block" />
          <span className="hidden max-w-40 truncate text-xs text-slate-700 md:inline">{a.name}</span>
          <ThemeToggle />
          <button title={t("Sign out")} aria-label={t("Sign out")} onClick={signOut} className="ml-1 rounded-xl p-2.5 text-slate-600 hover:bg-red-50/80 hover:text-red-600"><LogOut size={17} aria-hidden="true" /></button>
        </nav>
      </GlassHeader>
      <main id="main" tabIndex={-1} className="mx-auto max-w-[1440px] px-4 pb-10 pt-24 outline-none fade-up sm:px-6 lg:px-8"><Outlet /></main>
    </div>
  );
}
