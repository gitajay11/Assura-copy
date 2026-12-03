import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useNavigate } from "react-router-dom";
import PortalMark from "../../components/PortalMark";
import { LayoutDashboard, LogOut, Search } from "lucide-react";
import { patientAuth } from "../../lib/api";
import ThemeToggle from "../../components/ThemeToggle";
import { cn } from "../../lib/utils";
import { t } from "../../lib/i18n";

const link = ({ isActive }) =>
  cn("flex min-h-10 items-center gap-1.5 rounded-xl px-3.5 py-2 text-sm font-medium transition",
    isActive ? "bg-white/70 text-teal-700 shadow-sm ring-1 ring-white/60" : "text-slate-700 hover:bg-white/50 hover:text-slate-900");

/** Patient portal shell: requires a patient sign-in. A floating glass bar sits over soft colour, so the page scrolls behind it. */
export default function PatientLayout() {
  const nav = useNavigate();
  const [a, setA] = useState(patientAuth.get());
  const [raised, setRaised] = useState(false);

  useEffect(() => {
    const lost = (e) => {
      if (e.detail?.role !== "patient") return;
      setA(null);
      nav("/patient/login", { replace: true });
    };
    window.addEventListener("assura-auth-lost", lost);
    return () => window.removeEventListener("assura-auth-lost", lost);
  }, [nav]);

  useEffect(() => {
    const onScroll = () => setRaised(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  if (!a?.token) return <Navigate to="/patient/login" replace />;
  const signOut = () => { patientAuth.clear(); setA(null); nav("/patient/login", { replace: true }); };

  return (
    <div className="relative min-h-screen overflow-x-clip">
      {/* colour for the glass to pick up: three soft blobs on a pale wash */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 bg-gradient-to-b from-teal-50 to-slate-50">
        <div className="absolute -left-24 top-10 h-[28rem] w-[28rem] rounded-full bg-teal-300/35 blur-3xl" />
        <div className="absolute right-[-6rem] top-[22rem] h-[32rem] w-[32rem] rounded-full bg-sky-300/30 blur-3xl" />
        <div className="absolute bottom-[-8rem] left-1/3 h-[26rem] w-[26rem] rounded-full bg-emerald-200/30 blur-3xl" />
      </div>
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <header className="fixed inset-x-0 top-3 z-30 px-3 sm:px-6">
        <div className={cn("mx-auto flex h-14 max-w-[1440px] items-center justify-between gap-3 rounded-2xl border border-white/60 bg-white/45 px-3 backdrop-blur-xl backdrop-saturate-150 ring-1 ring-black/[0.03] transition-shadow duration-300 sm:px-4",
          raised ? "shadow-[0_12px_40px_rgba(3,105,161,0.18)]" : "shadow-[0_6px_24px_rgba(3,105,161,0.08)]")}>
          <Link to="/patient" className="flex items-center gap-2 font-bold text-teal-700"><PortalMark portal="patient" />{t(" Assura ")}<span className="hidden text-xs font-normal text-slate-600 sm:inline">{t("Patient portal")}</span></Link>
          <nav aria-label={t("Primary")} className="flex items-center gap-1">
            <NavLink to="/patient" end className={link}><LayoutDashboard size={15} /> <span className="hidden sm:inline">{t("Dashboard")}</span></NavLink>
            {/* the existing track-a-claim page (policy number + date of birth) */}
            <NavLink to="/track" className={link}><Search size={15} /> <span className="hidden sm:inline">{t("Track my claim")}</span></NavLink>
            <span className="mx-2 hidden h-5 w-px bg-slate-300/70 sm:block" />
            <span className="hidden max-w-40 truncate text-xs text-slate-700 md:inline">{a.name}</span>
            <ThemeToggle />
            <button title={t("Sign out")} aria-label={t("Sign out")} onClick={signOut} className="ml-1 rounded-xl p-2.5 text-slate-600 hover:bg-red-50/80 hover:text-red-600"><LogOut size={17} aria-hidden="true" /></button>
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto max-w-[1440px] px-4 pb-10 pt-24 outline-none fade-up sm:px-6 lg:px-8"><Outlet /></main>
    </div>
  );
}
