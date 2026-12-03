import { useId, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Eye, EyeOff, Lock, User } from "lucide-react";
import { Button, Card, CardBody } from "./ui/ui";
import { ErrorBox } from "./shared";
import ThemeToggle from "./ThemeToggle";
import { validateEmail, validatePassword } from "../lib/validate";
import { cn } from "../lib/utils";
import { t } from "../lib/i18n";

/**
 * Shared sign-in screen for the hospital portal, the insurer console and the patient portal.
 * `login(id, password)` must resolve on success (the caller stores the token and navigates) or throw.
 * Fields are validated in the browser first (clear, specific messages); the server validates again.
 */
export default function LoginCard({
  icon: Icon, heading, subtitle, placeholder, login, footer,
  idLabel = "Login id (email)", idType = "email", validateId = validateEmail, inputMode,
}) {
  const uid = useId();
  const idErrId = `${uid}-id-err`;
  const pwErrId = `${uid}-pw-err`;
  const [id, setId] = useState("");
  const [pw, setPw] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [touched, setTouched] = useState({});

  const idErr = validateId(id);
  const pwErr = validatePassword(pw);
  const showIdErr = touched.id && idErr;
  const showPwErr = touched.pw && pwErr;

  const submit = async (e) => {
    e.preventDefault();
    setTouched({ id: true, pw: true });
    if (idErr || pwErr) return;                    // stop here: tell the user what to fix instead of calling the server
    setBusy(true);
    setError(null);
    try {
      await login(id.trim(), pw);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };

  const field = (bad) =>
    cn("h-11 w-full rounded-lg border bg-white pl-10 text-sm outline-none transition focus:ring-2",
      bad ? "border-red-500 focus:border-red-500 focus:ring-red-100" : "border-slate-300 hover:border-slate-400 focus:border-teal-500 focus:ring-teal-100");

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-teal-50 via-white to-sky-50 px-4 py-10">
      <main className="fade-up w-full max-w-md space-y-4">
        <div className="flex items-center justify-between">
          <Link to="/" className="inline-flex items-center gap-1.5 rounded-md py-1 text-sm font-medium text-slate-600 hover:text-teal-700">
            <ArrowLeft size={16} aria-hidden="true" />{t(" All portals")}</Link>
          <ThemeToggle />
        </div>
        <Card className="shadow-lg shadow-sky-900/5">
          <CardBody className="space-y-6 p-7 sm:p-8">
            <div className="flex items-center gap-3">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-teal-600 text-white"><Icon size={22} aria-hidden="true" /></span>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-teal-700">{heading}</p>
                <h1 className="text-xl font-semibold leading-tight">{t("Sign in")}</h1>
              </div>
            </div>
            <p className="-mt-2 text-sm text-slate-600">{subtitle}</p>
            <form onSubmit={submit} noValidate className="space-y-4">
              <div>
                <label htmlFor={`${uid}-id`} className="mb-1.5 block text-sm font-medium text-slate-700">{t(idLabel)}</label>
                <div className="relative">
                  <User size={16} className="absolute left-3.5 top-3.5 text-slate-500" aria-hidden="true" />
                  <input id={`${uid}-id`} type={idType} inputMode={inputMode} value={id} autoComplete="username" autoFocus
                    onChange={(e) => { setId(e.target.value); setError(null); }} onBlur={() => setTouched((t) => ({ ...t, id: true }))}
                    placeholder={placeholder} aria-invalid={!!showIdErr} aria-describedby={showIdErr ? idErrId : undefined}
                    className={cn(field(showIdErr), "pr-3")} />
                </div>
                {showIdErr && <p id={idErrId} className="mt-1.5 text-sm text-red-700">{idErr}</p>}
              </div>
              <div>
                <label htmlFor={`${uid}-pw`} className="mb-1.5 block text-sm font-medium text-slate-700">{t("Password")}</label>
                <div className="relative">
                  <Lock size={16} className="absolute left-3.5 top-3.5 text-slate-500" aria-hidden="true" />
                  <input id={`${uid}-pw`} type={show ? "text" : "password"} value={pw} autoComplete="current-password"
                    onChange={(e) => { setPw(e.target.value); setError(null); }} onBlur={() => setTouched((t) => ({ ...t, pw: true }))}
                    aria-invalid={!!showPwErr} aria-describedby={showPwErr ? pwErrId : undefined}
                    className={cn(field(showPwErr), "pr-12")} />
                  <button type="button" onClick={() => setShow(!show)} aria-label={show ? t("Hide password") : t("Show password")} aria-pressed={show}
                    className="absolute right-1 top-1 flex h-9 w-10 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-800">
                    {show ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}
                  </button>
                </div>
                {showPwErr && <p id={pwErrId} className="mt-1.5 text-sm text-red-700">{pwErr}</p>}
              </div>
              <ErrorBox error={error} />
              <Button size="lg" className="w-full" loading={busy}>{busy ? t("Signing in...") : t("Sign in")}</Button>
            </form>
            {footer}
          </CardBody>
        </Card>
        <p className="text-center text-xs text-slate-500">{t("Demo with synthetic data. Logins are listed in CREDENTIALS.md.")}</p>
      </main>
    </div>
  );
}
