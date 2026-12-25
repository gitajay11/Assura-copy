import { Suspense, useEffect, useState } from "react";
import NotificationBell from "../../components/NotificationBell";
import { Loading } from "../../components/shared";
import { Link, Navigate, Outlet, useNavigate } from "react-router-dom";
import PortalMark from "../../components/PortalMark";
import { FilePlus2, LayoutDashboard, LogOut, Repeat } from "lucide-react";
import { auth } from "../../lib/api";
import ThemeToggle from "../../components/ThemeToggle";
import { BottomNav, GlassBackdrop, GlassHeader, TopLinks } from "../../components/GlassNav";
import { t } from "../../lib/i18n";

export default function HospitalLayout() {
  const nav = useNavigate();
  const [a, setA] = useState(auth.get());

  // an expired or rejected token anywhere in the portal returns the user to the sign-in page
  useEffect(() => {
    const lost = (e) => {
      if (e.detail?.role !== "hospital") return;
      setA(null);
      nav("/hospital/login", { replace: true });
    };
    window.addEventListener("assura-auth-lost", lost);
    return () => window.removeEventListener("assura-auth-lost", lost);
  }, [nav]);

  if (!a?.token) return <Navigate to="/hospital/login" replace />;
  const signOut = () => { auth.clear(); setA(null); nav("/hospital/login", { replace: true }); };

  const links = [
    { to: "/hospital", end: true, icon: LayoutDashboard, label: t("Dashboard") },
    { to: "/hospital/submit", icon: FilePlus2, label: t("New claim") },
    { to: "/", end: true, icon: Repeat, label: t("Switch portal") },
  ];

  return (
    <div className="relative min-h-screen overflow-x-clip">
      <GlassBackdrop />
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <GlassHeader>
        <Link to="/hospital" className="flex min-w-0 items-center gap-2 font-bold text-teal-700">
          <PortalMark portal="hospital" />
          <span className="truncate">{a.hospital}</span>
        </Link>
        <nav aria-label={t("Primary")} className="flex shrink-0 items-center gap-1">
          <TopLinks items={links} />
          <span className="mx-2 hidden h-5 w-px bg-slate-300/70 sm:block" />
          <span className="hidden text-xs text-slate-500 md:inline">{a.login_id}</span>
          <NotificationBell role="hospital" />
          <ThemeToggle />
          <button title={t("Sign out")} aria-label={t("Sign out")} onClick={signOut} className="ml-1 rounded-lg p-2.5 text-slate-600 hover:bg-red-50/80 hover:text-red-600"><LogOut size={17} aria-hidden="true" /></button>
        </nav>
      </GlassHeader>
      <main id="main" tabIndex={-1} className="mx-auto max-w-[1440px] px-4 pb-28 pt-24 sm:pb-8 outline-none fade-up sm:px-6 lg:px-8"><Suspense fallback={<Loading />}><Outlet /></Suspense></main>
      <BottomNav items={links} label={t("Primary")} />
    </div>
  );
}
