import { useEffect } from "react";
import { Link } from "react-router-dom";
import PortalMark from "../components/PortalMark";
import ThemeToggle from "../components/ThemeToggle";
import SiteFooter from "../components/SiteFooter";
import { BackLink, GlassBackdrop, GlassHeader } from "../components/GlassNav";
import { t, useLang } from "../lib/i18n";

// The text itself stays in English in every language, so there is only one version of what it says.
const PAGES = {
  privacy: {
    title: "Privacy",
    intro: "Assura is a demonstration. Please do not enter real medical, policy or identity details.",
    parts: [
      ["What is stored", ["If you sign up: your name, email address and mobile number, and your password only as a salted hash that cannot be read back.",
        "If you buy a demo policy: the date of birth, gender and health conditions you enter.",
        "If a claim is raised: the documents that are uploaded, what was read from them, the decision, and a log of every change.",
        "Your choice of language for emails, and a record of the emails sent to you."]],
      ["What stays in your browser", ["Your sign-in session, language, light or dark theme, and which notifications you have seen. There are no advertising or tracking cookies."]],
      ["Services that process it", ["Hosting: Vercel (this website) and Render (the application server).", "Database: Neon.",
        "AI: Groq reads uploaded documents and helps write explanations and answers. Google Gemini is used for the patient assistant when Groq is not available. Questions you speak are sent to Groq to be turned into text.",
        "Email: Brevo sends the claim and policy emails."]],
      ["Who can see it", ["A patient sees only their own policies and claims. A hospital sees only the claims it raised. An insurer sees only the claims made on its policies.",
        "Someone who has both a policy number and the matching date of birth can see the status of that policy's claims."]],
      ["Decisions", ["The AI does not decide claims. Policy rules check the cover and a person makes the decision."]],
    ],
  },
  terms: {
    title: "Terms",
    intro: "Assura is a demonstration of software for cashless health insurance claims.",
    parts: [
      ["What it is not", ["It is not an insurer, a broker or a hospital. A policy bought here gives no real cover, no payment is taken, and no claim is paid.",
        "Nothing here is medical, legal or insurance advice."]],
      ["Using it", ["Use made-up details. Do not upload real medical records or anyone else's personal documents.",
        "Do not try to open other people's accounts or claims, or to disrupt the service."]],
      ["What to expect", ["What the AI reads and explains can be wrong. That is why a reviewer checks every claim.",
        "The demo may change, stop or be reset at any time, and data in it may be deleted."]],
    ],
  },
};

export default function Legal({ page }) {
  const p = PAGES[page];
  const { lang } = useLang();
  useEffect(() => { window.scrollTo(0, 0); }, [page]);
  return (
    <div className="relative flex min-h-screen flex-col overflow-x-clip">
      <GlassBackdrop />
      <GlassHeader>
        <Link to="/" className="flex items-center gap-2 text-xl font-bold text-teal-700"><PortalMark portal="assura" size={34} />Assura</Link>
        <div className="flex items-center gap-1"><ThemeToggle /></div>
      </GlassHeader>
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 pb-16 pt-24 sm:px-6">
        <BackLink to="/">{t("Home")}</BackLink>
        <h1 className="mt-6 text-3xl font-bold text-slate-900 sm:text-4xl">{t(p.title)}</h1>
        {lang !== "en" && <p className="mt-2 text-sm text-slate-600">{t("This page is available in English only.")}</p>}
        <div lang="en">
          <p className="mt-3 text-lg text-slate-700">{p.intro}</p>
          {p.parts.map(([h, items]) => (
            <section key={h} className="mt-8">
              <h2 className="text-lg font-semibold text-slate-900">{h}</h2>
              {items.length === 1 ? <p className="mt-2 text-slate-700">{items[0]}</p> : <ul className="mt-2 list-disc space-y-2 pl-5 text-slate-700">{items.map((x) => <li key={x}>{x}</li>)}</ul>}
            </section>
          ))}
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
