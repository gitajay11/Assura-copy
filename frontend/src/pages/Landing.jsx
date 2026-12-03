import { Link } from "react-router-dom";
import { ArrowRight, Building2, ClipboardCheck, FileSearch, HeartPulse, Scale, ShieldCheck, UserCheck } from "lucide-react";
import { Card, CardBody } from "../components/ui/ui";
import ThemeToggle from "../components/ThemeToggle";
import { t } from "../lib/i18n";

const PORTALS = [
  { to: "/hospital", icon: Building2, who: "For hospital billing desks", title: "Hospital portal", text: "Raise a cashless claim, upload missing documents and answer insurer queries.", cta: "Hospital sign-in" },
  { to: "/patient", icon: HeartPulse, who: "For patients", title: "Patient portal", text: "See your policies and follow every claim, with plain-language reasons if something is not covered.", cta: "Patient sign-in" },
  { to: "/console", icon: ClipboardCheck, who: "For insurance reviewers", title: "Insurer console", text: "Review AI recommendations with the policy clause quoted, then approve, query or reject.", cta: "Insurer sign-in" },
];

const PRINCIPLES = [
  { icon: FileSearch, title: "AI reads and explains", text: "Documents are read and summarised automatically, each field with a confidence score." },
  { icon: Scale, title: "Rules decide", text: "Coverage is checked by fixed policy rules. Every result quotes the clause it came from." },
  { icon: UserCheck, title: "A person finalises", text: "A human reviewer approves every claim, and every change is written to an audit log." },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-teal-50 via-white to-slate-50">
      <a href="#portals" className="skip-link">{t("Skip to portals")}</a>
      <header className="mx-auto flex max-w-5xl items-center justify-between px-4 py-5">
        <span className="flex items-center gap-2 text-xl font-bold text-teal-700"><ShieldCheck size={26} aria-hidden="true" />{t(" Assura")}</span>
        <div className="flex items-center gap-1"><Link to="/track" className="rounded-lg px-3 py-2 text-sm font-medium text-teal-700 hover:bg-teal-50">{t("Track a claim")}</Link><ThemeToggle /></div>
      </header>

      <main className="mx-auto max-w-5xl px-4 pb-16">
        <section className="fade-up py-10 text-center sm:py-14">
          <p className="mx-auto mb-4 inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 text-xs font-medium text-teal-700 ring-1 ring-teal-200">
            <ShieldCheck size={14} aria-hidden="true" />{t(" Decision support. A human always decides.")}</p>
          <h1 className="mx-auto max-w-2xl text-balance text-3xl font-bold tracking-tight text-slate-900 sm:text-5xl">{t("Cashless claims, settled with clarity")}</h1>
          <p className="mx-auto mt-4 max-w-xl text-pretty text-base text-slate-600 sm:text-lg">{t("Assura helps hospitals, patients and insurers move a claim from admission to payment, and shows exactly why every decision was made.")}</p>
        </section>

        <section id="portals" aria-label={t("Choose your portal")} className="grid gap-5 md:grid-cols-3">
          {PORTALS.map(({ to, icon: Icon, who, title, text, cta }, i) => (
            <Link key={to} to={to} className="fade-up group block rounded-xl" style={{ animationDelay: `${i * 60}ms` }}>
              <Card className="h-full transition duration-200 group-hover:-translate-y-0.5 group-hover:border-teal-300 group-hover:shadow-lg group-hover:shadow-sky-900/5">
                <CardBody className="flex h-full flex-col gap-3 p-6">
                  <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-teal-50 text-teal-600 transition group-hover:bg-teal-600 group-hover:text-white">
                    <Icon size={26} aria-hidden="true" />
                  </span>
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

        <section aria-label={t("How Assura works")} className="mt-14 rounded-2xl border border-slate-200 bg-white p-6 sm:p-8">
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
