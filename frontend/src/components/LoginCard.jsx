import { useState } from "react";
import { Link } from "react-router-dom";
import { Eye, EyeOff, Lock, User } from "lucide-react";
import { Button, Card, CardBody } from "./ui/ui";
import { ErrorBox } from "./shared";
import { validateEmail, validatePassword } from "../lib/validate";
import { cn } from "../lib/utils";

/**
 * Shared sign-in screen for the hospital portal, the insurer console and the patient portal.
 * `login(id, password)` must resolve on success (the caller stores the token and navigates) or throw.
 * Fields are validated in the browser first (clear, specific messages); the server validates again.
 */
export default function LoginCard({
  icon: Icon, heading, subtitle, placeholder, login, footer,
  idLabel = "Login id (email)", idType = "email", validateId = validateEmail, inputMode,
}) {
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
    cn("h-10 w-full rounded-lg border pl-9 text-sm outline-none focus:ring-2",
      bad ? "border-red-400 focus:border-red-500 focus:ring-red-100" : "border-slate-300 focus:border-teal-500 focus:ring-teal-100");

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-teal-50 via-white to-sky-50 px-4 py-10">
      <div className="w-full max-w-md space-y-4">
        <Link to="/" className="flex items-center justify-center gap-2 text-xl font-bold text-teal-700">
          <Icon /> {heading}
        </Link>
        <Card className="shadow-md">
          <CardBody className="space-y-5 p-7">
            <div>
              <h1 className="text-xl font-semibold">Sign in</h1>
              <p className="text-sm text-slate-500">{subtitle}</p>
            </div>
            <form onSubmit={submit} noValidate className="space-y-4">
              <label className="block">
                <span className="mb-1 block text-xs font-medium text-slate-600">{idLabel}</span>
                <div className="relative">
                  <User size={16} className="absolute left-3 top-2.5 text-slate-400" />
                  <input type={idType} inputMode={inputMode} value={id} autoComplete="username" autoFocus
                    onChange={(e) => { setId(e.target.value); setError(null); }} onBlur={() => setTouched((t) => ({ ...t, id: true }))}
                    placeholder={placeholder} aria-invalid={!!showIdErr} className={cn(field(showIdErr), "pr-3")} />
                </div>
                {showIdErr && <span className="mt-1 block text-xs text-red-600">{idErr}</span>}
              </label>
              <label className="block">
                <span className="mb-1 block text-xs font-medium text-slate-600">Password</span>
                <div className="relative">
                  <Lock size={16} className="absolute left-3 top-2.5 text-slate-400" />
                  <input type={show ? "text" : "password"} value={pw} autoComplete="current-password"
                    onChange={(e) => { setPw(e.target.value); setError(null); }} onBlur={() => setTouched((t) => ({ ...t, pw: true }))}
                    aria-invalid={!!showPwErr} className={cn(field(showPwErr), "pr-10")} />
                  <button type="button" onClick={() => setShow(!show)} title={show ? "Hide password" : "Show password"}
                    className="absolute right-3 top-2.5 text-slate-400 hover:text-slate-600">
                    {show ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
                {showPwErr && <span className="mt-1 block text-xs text-red-600">{pwErr}</span>}
              </label>
              <ErrorBox error={error} />
              <Button size="lg" className="w-full" disabled={busy}>{busy ? "Signing in..." : "Sign in"}</Button>
            </form>
            {footer}
          </CardBody>
        </Card>

      </div>
    </div>
  );
}
