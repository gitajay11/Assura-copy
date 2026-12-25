import { Suspense, useEffect, useState } from "react";
import NotificationBell from "../../components/NotificationBell";
import { Loading } from "../../components/shared";
import { BottomNav, GlassBackdrop, GlassHeader, TopLinks } from "../../components/GlassNav";
import { Link, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import PortalMark from "../../components/PortalMark";
import { LayoutDashboard, LogOut, Repeat, Search, ShieldPlus, UserRound } from "lucide-react";
import { patientAuth } from "../../lib/api";
import ThemeToggle from "../../components/ThemeToggle";
import { t } from "../../lib/i18n";

/** Patient portal shell: requires a patient sign-in. A floating glass bar sits over soft colour, so the page scrolls behind it. */
export default function PatientLayout() {
  const nav = useNavigate();
  const buying = useLocation().pathname === "/patient/buy";      // phones: that page has its own bar with the price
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

  // "Track my claim" is the existing policy number + date of birth page
  const links = [
    { to: "/patient", end: true, icon: LayoutDashboard, label: t("Dashboard") },
    { to: "/patient/buy", icon: ShieldPlus, label: t("Buy a policy") },
    { to: "/patient/profile", icon: UserRound, label: t("Profile") },
    { to: "/track", icon: Search, label: t("Track my claim") },
    { to: "/", end: true, icon: Repeat, label: t("Switch portal"), iconOnly: true },
  ];

  return (
    <div className="relative min-h-screen overflow-x-clip">
      <GlassBackdrop />
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <GlassHeader>
        <Link to="/patient" className="flex min-w-0 items-center gap-2 font-bold text-teal-700"><PortalMark portal="patient" /><span className="truncate sm:max-md:sr-only">{t(" Assura ")}</span><span className="hidden text-xs font-normal text-slate-600 2xl:inline">{t("Patient portal")}</span></Link>
        <nav aria-label={t("Primary")} className="flex shrink-0 items-center gap-1">
          <TopLinks items={links} />
          <span className="mx-2 hidden h-5 w-px bg-slate-300/70 sm:block" />
          <span className="hidden max-w-40 truncate text-xs text-slate-700 2xl:inline">{a.name}</span>
          <NotificationBell role="patient" />
          <ThemeToggle />
          <button title={t("Sign out")} aria-label={t("Sign out")} onClick={signOut} className="ml-1 rounded-xl p-2.5 text-slate-600 hover:bg-red-50/80 hover:text-red-600"><LogOut size={17} aria-hidden="true" /></button>
        </nav>
      </GlassHeader>
      <main id="main" tabIndex={-1} className="mx-auto max-w-[1440px] px-4 pb-28 pt-24 sm:pb-10 outline-none fade-up sm:px-6 lg:px-8"><Suspense fallback={<Loading />}><Outlet /></Suspense></main>
      {!buying && <BottomNav items={links} label={t("Primary")} />}
    </div>
  );
}
