import { Link } from "react-router-dom";
import { Building2, ClipboardCheck, HeartPulse, ShieldCheck } from "lucide-react";
import { Card, CardBody } from "../components/ui/ui";

const PORTALS = [
  { to: "/hospital", icon: Building2, title: "Hospital portal", text: "Raise a cashless claim, upload missing documents and answer queries.", cta: "Hospital sign-in" },
  { to: "/patient", icon: HeartPulse, title: "Patient portal", text: "Sign in with your email or mobile number to see your policies and all your claims: active, completed and rejected.", cta: "Patient sign-in" },
  { to: "/console", icon: ClipboardCheck, title: "Insurer console", text: "Insurance provider sign-in. Review AI recommendations with policy citations, then approve, query or reject.", cta: "Insurer sign-in" },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-teal-50 to-slate-50">
      <div className="mx-auto max-w-5xl px-4 py-14">
        <div className="mb-10 text-center">
          <div className="mb-3 flex items-center justify-center gap-2 text-3xl font-bold text-teal-700"><ShieldCheck size={34} /> Assura</div>
          <p className="text-slate-600">AI cashless claims, discharge and claim-status copilot. The AI recommends; a human decides.</p>
          <p className="mt-1 text-xs text-slate-400">Demo with synthetic data. Demo logins are listed in CREDENTIALS.md.</p>
        </div>
        <div className="grid gap-5 md:grid-cols-3">
          {PORTALS.map(({ to, icon: Icon, title, text, cta }) => (
            <Link key={to} to={to}>
              <Card className="h-full transition hover:-translate-y-0.5 hover:shadow-md">
                <CardBody className="space-y-3">
                  <Icon className="text-teal-600" size={30} />
                  <h2 className="text-lg font-semibold">{title}</h2>
                  <p className="text-sm text-slate-600">{text}</p>
                  <span className="inline-block text-sm font-medium text-teal-700">{cta} →</span>
                </CardBody>
              </Card>
            </Link>
          ))}
        </div>
        <p className="mt-8 text-center text-sm text-slate-500">
          Just want to check a claim without signing in? <Link to="/track" className="font-medium text-teal-700 hover:underline">Track it with your policy number</Link>
        </p>
      </div>
    </div>
  );
}
