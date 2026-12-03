import { Navigate, useNavigate } from "react-router-dom";
import { Landmark } from "lucide-react";
import { api, insurerAuth } from "../../lib/api";
import LoginCard from "../../components/LoginCard";
import { t } from "../../lib/i18n";


export default function ConsoleLogin() {
  const nav = useNavigate();
  if (insurerAuth.get()?.token) return <Navigate to="/console" replace />;
  return (
    <LoginCard icon={Landmark} heading={t("Assura · Insurer console")} subtitle={t("Use the login id issued to your insurance provider.")}
      placeholder="assura@insurerprovidername.com"
      login={async (id, pw) => {
        const r = await api.insurerLogin(id, pw);
        insurerAuth.set({ token: r.token, provider: r.provider, provider_name: r.provider_name, provider_short: r.provider_short, login_id: r.login_id });
        nav("/console", { replace: true });   // straight to that provider's own dashboard
      }} />
  );
}
