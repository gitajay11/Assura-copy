import { Navigate, useNavigate } from "react-router-dom";
import { Building2 } from "lucide-react";
import { api, auth } from "../../lib/api";
import LoginCard from "../../components/LoginCard";
import { t } from "../../lib/i18n";


export default function HospitalLogin() {
  const nav = useNavigate();
  if (auth.get()?.token) return <Navigate to="/hospital" replace />;
  return (
    <LoginCard icon={Building2} heading={t("Assura · Hospital portal")} subtitle={t("Use the login id issued to your hospital.")}
      placeholder="assura@hospitalname.com"
      login={async (id, pw) => {
        const r = await api.hospitalLogin(id, pw);
        auth.set({ token: r.token, hospital: r.hospital, login_id: r.login_id });
        nav("/hospital", { replace: true });   // straight to that hospital's dashboard
      }} />
  );
}
