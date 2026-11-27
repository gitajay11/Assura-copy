import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useNavigate } from "react-router-dom";
import { LayoutList, Landmark, LogOut, Repeat } from "lucide-react";
import { insurerAuth } from "../lib/api";
import { cn } from "../lib/utils";

const link = ({ isActive }) =>
  cn("flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium", isActive ? "bg-teal-50 text-teal-700" : "text-slate-600 hover:bg-slate-100");

/** Insurer console shell: requires an insurer sign-in and shows which provider is signed in. */
export default function Layout() {
  const nav = useNavigate();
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
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-3 px-4">
          <Link to="/console" className="flex min-w-0 items-center gap-2 font-bold text-teal-700">
            <Landmark className="shrink-0" />
            <span className="truncate">{a.provider_name}</span>
            <span className="hidden text-xs font-normal text-slate-400 sm:inline">Insurer console</span>
          </Link>
          <nav className="flex shrink-0 items-center gap-1">
            <NavLink to="/console" end className={link}><LayoutList size={15} /> <span className="hidden sm:inline">Review queue</span></NavLink>
            <NavLink to="/" end className={link}><Repeat size={15} /> <span className="hidden sm:inline">Switch portal</span></NavLink>
            <span className="mx-2 hidden h-5 w-px bg-slate-200 sm:block" />
            <span className="hidden text-xs text-slate-400 md:inline">{a.login_id}</span>
            <button title="Sign out" onClick={signOut} className="ml-1 rounded-lg p-2 text-slate-400 hover:bg-red-50 hover:text-red-600"><LogOut size={17} /></button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6"><Outlet /></main>
    </div>
  );
}
