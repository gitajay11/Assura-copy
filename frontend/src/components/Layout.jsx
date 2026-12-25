import { Suspense, useEffect, useState } from "react";
import NotificationBell from "./NotificationBell";
import { Loading } from "./shared";
import { Link, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import PortalMark from "./PortalMark";
import { BarChart3, LayoutList, LogOut, Repeat } from "lucide-react";
import { insurerAuth } from "../lib/api";
import ThemeToggle from "./ThemeToggle";
import { cn } from "../lib/utils";
import { BottomNav, GlassBackdrop, GlassHeader, TopLinks } from "./GlassNav";
import { t } from "../lib/i18n";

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

  const links = [
    { to: "/console", end: true, icon: LayoutList, label: t("Review queue") },
    { to: "/console/analytics", icon: BarChart3, label: t("Analytics") },
    { to: "/", end: true, icon: Repeat, label: t("Switch portal") },
  ];

  return (
    <div className="relative min-h-screen overflow-x-clip">
      <GlassBackdrop />
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <GlassHeader max={wide ? "max-w-[110rem]" : "max-w-[1440px]"}>
        <Link to="/console" className="flex min-w-0 items-center gap-2 font-bold text-teal-700">
          <PortalMark portal="insurer" />
          <span className="truncate">{a.provider_name}</span>
          <span className="hidden text-xs font-normal text-slate-500 sm:inline">{t("Insurer console")}</span>
        </Link>
        <nav aria-label={t("Primary")} className="flex shrink-0 items-center gap-1">
          <TopLinks items={links} />
          <span className="mx-2 hidden h-5 w-px bg-slate-200 sm:block" />
          <span className="mr-1 hidden text-xs text-slate-500 md:inline">{a.login_id}</span>
          <NotificationBell role="insurer" />
          <ThemeToggle />
          <button title={t("Sign out")} aria-label={t("Sign out")} onClick={signOut} className="ml-1 rounded-lg p-2.5 text-slate-600 hover:bg-red-50/80 hover:text-red-600"><LogOut size={17} aria-hidden="true" /></button>
        </nav>
      </GlassHeader>
      <main id="main" tabIndex={-1} className={cn("mx-auto px-4 outline-none fade-up", wide ? "max-w-[110rem] pb-36 pt-[5.25rem] sm:pb-20 lg:pb-3" : "max-w-[1440px] pb-28 pt-24 sm:px-6 sm:pb-6 lg:px-8")}><Suspense fallback={<Loading />}><Outlet /></Suspense></main>
      <BottomNav items={links} label={t("Primary")} />
    </div>
  );
}
