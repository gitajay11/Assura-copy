import { Link, Navigate, useNavigate } from "react-router-dom";
import { api, patientAuth } from "../../lib/api";
import { validateIdentifier } from "../../lib/validate";
import LoginCard from "../../components/LoginCard";
import { t } from "../../lib/i18n";


export default function PatientLogin() {
  const nav = useNavigate();
  if (patientAuth.get()?.token) return <Navigate to="/patient" replace />;
  return (
    <LoginCard portal="patient" heading={t("Assura · Patient portal")} subtitle={t("Sign in with your email address or mobile number.")}
      idLabel="Email or mobile number" idType="text" inputMode="email" validateId={validateIdentifier}
      placeholder={t("name@example.com or 10-digit mobile")}
      footer={<div className="space-y-2"><p className="text-center text-sm text-slate-600">{t("New to Assura? ")}<Link to="/patient/signup" className="font-semibold text-teal-700 hover:underline">{t("Create an account")}</Link></p><p className="text-center text-sm text-slate-500">{t("Just want to check a claim? ")}<Link to="/track" className="font-medium text-teal-700 hover:underline">{t("Track it with your policy number")}</Link></p></div>}
      login={async (id, pw) => {
        const r = await api.patientLogin(id, pw);
        patientAuth.set({ token: r.token, name: r.name, patient_id: r.patient_id, login_id: r.login_id });
        nav("/patient", { replace: true });   // straight to the patient's own dashboard
      }} />
  );
}
