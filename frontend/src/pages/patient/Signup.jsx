import { useId, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ArrowLeft, Eye, EyeOff } from "lucide-react";
import PortalMark from "../../components/PortalMark";
import ThemeToggle from "../../components/ThemeToggle";
import { Button, Card, CardBody } from "../../components/ui/ui";
import { ErrorBox } from "../../components/shared";
import { api, patientAuth } from "../../lib/api";
import { cn } from "../../lib/utils";
import { t } from "../../lib/i18n";

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;
const NAME = /^[A-Za-z][A-Za-z .'-]{0,49}$/;

/** Returns an error message per field ("" when fine); the server checks all of this again. */
function check(f) {
  const name = (v, missing) => (!v.trim() ? missing : NAME.test(v.trim()) ? "" : t("Names can use letters, spaces, dots, hyphens and apostrophes only"));
  let d = f.mobile.replace(/[\s\-()]/g, "").replace(/^\+/, "");
  if (d.length === 12 && d.startsWith("91")) d = d.slice(2);
  else if (d.length === 11 && d.startsWith("0")) d = d.slice(1);
  return {
    first_name: name(f.first_name, t("Enter your first name")),
    last_name: name(f.last_name, t("Enter your last name")),
    mobile: !f.mobile.trim() ? t("Enter your mobile number") : /^[6-9]\d{9}$/.test(d) ? "" : t("Enter a valid 10-digit mobile number (it starts with 6, 7, 8 or 9)"),
    email: !f.email.trim() ? t("Enter your email address") : EMAIL.test(f.email.trim()) ? "" : t("Enter a valid email address, for example name@example.com"),
    password: !f.password ? t("Enter a password") : f.password.length < 8 || !/[A-Za-z]/.test(f.password) || !/\d/.test(f.password) ? t("Password must be at least 8 characters with a letter and a number") : f.password.length > 128 ? t("Password is too long") : "",
    confirm_password: !f.confirm_password ? t("Re-enter your password") : f.confirm_password !== f.password ? t("The two passwords do not match") : "",
  };
}

export default function PatientSignup() {
  const nav = useNavigate();
  const uid = useId();
  const [f, setF] = useState({ first_name: "", last_name: "", mobile: "", email: "", password: "", confirm_password: "" });
  const [touched, setTouched] = useState({});
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  if (patientAuth.get()?.token) return <Navigate to="/patient" replace />;

  const errs = check(f);
  const set = (k) => (e) => { setF({ ...f, [k]: e.target.value }); setError(null); };
  const blur = (k) => () => setTouched((x) => ({ ...x, [k]: true }));
  const field = (k) => cn("h-11 w-full rounded-lg border bg-white px-3 text-sm outline-none transition focus:ring-2",
    touched[k] && errs[k] ? "border-red-500 focus:border-red-500 focus:ring-red-100" : "border-slate-300 hover:border-slate-400 focus:border-teal-500 focus:ring-teal-100");

  const submit = async (e) => {
    e.preventDefault();
    setTouched({ first_name: true, last_name: true, mobile: true, email: true, password: true, confirm_password: true });
    if (Object.values(errs).some(Boolean)) return;
    setBusy(true); setError(null);
    try {
      const r = await api.patientSignup({ ...f, first_name: f.first_name.trim(), last_name: f.last_name.trim(), email: f.email.trim(), mobile: f.mobile.trim() });
      patientAuth.set({ token: r.token, name: r.name, patient_id: r.patient_id, login_id: r.login_id });
      nav("/patient", { replace: true });
    } catch (err) { setError(err); setBusy(false); }
  };

  const Field = ({ k, label, type = "text", auto, inputMode, placeholder, children }) => (
    <div>
      <label htmlFor={`${uid}-${k}`} className="mb-1.5 block text-sm font-medium text-slate-700">{label}</label>
      <div className="relative">
        <input id={`${uid}-${k}`} type={type} inputMode={inputMode} autoComplete={auto} placeholder={placeholder} value={f[k]} onChange={set(k)} onBlur={blur(k)}
          aria-invalid={!!(touched[k] && errs[k])} aria-describedby={touched[k] && errs[k] ? `${uid}-${k}-e` : undefined} className={cn(field(k), children && "pr-12")} />
        {children}
      </div>
      {touched[k] && errs[k] && <p id={`${uid}-${k}-e`} className="mt-1.5 text-sm text-red-700">{errs[k]}</p>}
    </div>
  );
  const eye = (
    <button type="button" onClick={() => setShow(!show)} aria-label={show ? t("Hide password") : t("Show password")} aria-pressed={show}
      className="absolute right-1 top-1 flex h-9 w-10 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-800">
      {show ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}
    </button>
  );
  const pwType = show ? "text" : "password";

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-teal-50 via-white to-sky-50 px-4 py-10">
      <main className="fade-up w-full max-w-lg space-y-4">
        <div className="flex items-center justify-between">
          <Link to="/patient/login" className="inline-flex items-center gap-1.5 rounded-md py-1 text-sm font-medium text-slate-600 hover:text-teal-700">
            <ArrowLeft size={16} aria-hidden="true" />{t("Back to sign in")}</Link>
          <ThemeToggle />
        </div>
        <Card className="shadow-lg shadow-sky-900/5">
          <CardBody className="space-y-5 p-7 sm:p-8">
            <div className="flex items-center gap-3">
              <PortalMark portal="patient" size={44} />
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-teal-700">{t("Assura · Patient portal")}</p>
                <h1 className="text-xl font-semibold leading-tight">{t("Create your account")}</h1>
              </div>
            </div>
            <form onSubmit={submit} noValidate className="space-y-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {Field({ k: "first_name", label: t("First name"), auto: "given-name" })}
                {Field({ k: "last_name", label: t("Last name"), auto: "family-name" })}
              </div>
              {Field({ k: "mobile", label: t("Mobile number"), type: "tel", auto: "tel", inputMode: "numeric", placeholder: t("10-digit mobile") })}
              {Field({ k: "email", label: t("Email address"), type: "email", auto: "email", inputMode: "email", placeholder: "name@example.com" })}
              {Field({ k: "password", label: t("Password"), type: pwType, auto: "new-password", children: eye })}
              {Field({ k: "confirm_password", label: t("Confirm password"), type: pwType, auto: "new-password" })}
              <p className="text-xs text-slate-500">{t("At least 8 characters, with a letter and a number. You can sign in with your email or mobile number.")}</p>
              <ErrorBox error={error} />
              <Button size="lg" className="w-full" loading={busy}>{busy ? t("Creating account...") : t("Create account")}</Button>
            </form>
            <p className="text-center text-sm text-slate-600">{t("Already registered? ")}<Link to="/patient/login" className="font-semibold text-teal-700 hover:underline">{t("Sign in")}</Link></p>
          </CardBody>
        </Card>
        <p className="text-center text-xs text-slate-500">{t("Demo with synthetic data. Please do not enter real personal details.")}</p>
      </main>
    </div>
  );
}
