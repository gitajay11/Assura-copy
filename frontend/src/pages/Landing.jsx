import { Link } from "react-router-dom";
import PortalMark from "../components/PortalMark";
import { ArrowRight, FileSearch, Scale, ShieldCheck, UserCheck } from "lucide-react";
import { Card, CardBody } from "../components/ui/ui";
import ThemeToggle from "../components/ThemeToggle";
import { GlassBackdrop, GlassHeader } from "../components/GlassNav";
import { t } from "../lib/i18n";

const PORTALS = [
  { to: "/hospital", portal: "hospital", who: "For hospital billing desks", title: "Hospital portal", text: "Raise a cashless claim, upload missing documents and answer insurer queries.", cta: "Hospital sign-in" },
  { to: "/patient", portal: "patient", who: "For patients", title: "Patient portal", text: "See your policies and follow every claim, with plain-language reasons if something is not covered.", cta: "Patient sign-in" },
  { to: "/console", portal: "insurer", who: "For insurance reviewers", title: "Insurer console", text: "Review AI recommendations with the policy clause quoted, then approve, query or reject.", cta: "Insurer sign-in" },
];

const PRINCIPLES = [
  { icon: FileSearch, title: "AI reads and explains", text: "Documents are read and summarised automatically, each field with a confidence score." },
  { icon: Scale, title: "Rules decide", text: "Coverage is checked by fixed policy rules. Every result quotes the clause it came from." },
  { icon: UserCheck, title: "A person finalises", text: "A human reviewer approves every claim, and every change is written to an audit log." },
];

export default function Landing() {
  return (
    <div className="relative min-h-screen overflow-x-clip">
      <GlassBackdrop />
      <a href="#portals" className="skip-link">{t("Skip to portals")}</a>
      <GlassHeader>
        <span className="flex items-center gap-2 text-xl font-bold text-teal-700"><PortalMark portal="assura" size={34} />{t(" Assura")}</span>
        <div className="flex items-center gap-1"><Link to="/track" className="rounded-xl px-3.5 py-2 text-sm font-medium text-teal-700 hover:bg-white/60">{t("Track a claim")}</Link><ThemeToggle /></div>
      </GlassHeader>

      <main className="mx-auto max-w-[1440px] px-4 pb-16 pt-24 sm:px-6 lg:px-8">
        <section className="fade-up py-12 text-center sm:py-16 lg:py-20">
          <p className="mx-auto mb-4 inline-flex items-center gap-1.5 rounded-full bg-white/70 px-3 py-1 text-xs font-medium text-teal-700 ring-1 ring-teal-200 backdrop-blur">
            <ShieldCheck size={14} aria-hidden="true" />{t(" Decision support. A human always decides.")}</p>
          <h1 className="mx-auto max-w-4xl text-balance text-3xl font-bold tracking-tight text-slate-900 sm:text-5xl lg:text-6xl">{t("Cashless claims, settled with clarity")}</h1>
          <p className="mx-auto mt-5 max-w-2xl text-pretty text-base text-slate-600 sm:text-lg lg:text-xl">{t("Assura helps hospitals, patients and insurers move a claim from admission to payment, and shows exactly why every decision was made.")}</p>
        </section>

        <section id="portals" aria-label={t("Choose your portal")} className="grid gap-5 md:grid-cols-3">
          {PORTALS.map(({ to, portal, who, title, text, cta }, i) => (
            <Link key={to} to={to} className="fade-up group block rounded-xl" style={{ animationDelay: `${i * 60}ms` }}>
              <Card className="h-full bg-white/75 backdrop-blur-md transition duration-200 group-hover:-translate-y-0.5 group-hover:border-teal-300 group-hover:shadow-lg group-hover:shadow-sky-900/5">
                <CardBody className="flex h-full flex-col gap-3 p-6 lg:p-8">
                  <PortalMark portal={portal} size={48} className="transition duration-200 group-hover:scale-105" />
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{t(who)}</p>
                  <h2 className="-mt-2 text-lg font-semibold">{t(title)}</h2>
                  <p className="flex-1 text-sm text-slate-600">{t(text)}</p>
                  <span className="inline-flex items-center gap-1 text-sm font-semibold text-teal-700">
                    {t(cta)} <ArrowRight size={16} className="transition group-hover:translate-x-1" aria-hidden="true" />
                  </span>
                </CardBody>
              </Card>
            </Link>
          ))}
        </section>

        <p className="mt-8 text-center text-sm text-slate-600">{t("Just want to check a claim without signing in?{v1}", { v1: " " })}
          <Link to="/track" className="font-semibold text-teal-700 underline-offset-2 hover:underline">{t("Track it with your policy number")}</Link>
        </p>

        <section aria-label={t("How Assura works")} className="mt-14 rounded-2xl border border-white/60 bg-white/70 p-6 backdrop-blur-md sm:p-8 lg:p-10">
          <h2 className="mb-6 text-center text-sm font-semibold uppercase tracking-wide text-slate-600">{t("How Assura works")}</h2>
          <ul className="grid gap-6 sm:grid-cols-3">
            {PRINCIPLES.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-teal-600"><Icon size={20} aria-hidden="true" /></span>
                <div>
                  <h3 className="font-semibold">{t(title)}</h3>
                  <p className="mt-0.5 text-sm text-slate-600">{t(text)}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>

        <p className="mt-8 text-center text-xs text-slate-500">{t("Demo with synthetic data. Demo logins are listed in CREDENTIALS.md.")}</p>
      </main>
    </div>
  );
}
