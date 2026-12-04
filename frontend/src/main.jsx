import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "./index.css";

// Clicking anywhere on a date field opens its calendar (browsers otherwise open it only from the small icon).
document.addEventListener("click", (e) => {
  const el = e.target;
  if (el instanceof HTMLInputElement && el.type === "date" && !el.disabled && !el.readOnly) {
    try { el.showPicker(); } catch { /* not supported or already open: the field still works by typing */ }
  }
});
import { LangProvider } from "./lib/i18n";
import PortalMeta from "./components/PortalMeta";
import Layout from "./components/Layout";
import Landing from "./pages/Landing";
import Dashboard from "./pages/Dashboard";
import Workspace from "./pages/Workspace";
import PatientLookup from "./pages/PatientLookup";
import PatientView from "./pages/PatientView";
import PatientLogin from "./pages/patient/Login";
import PatientSignup from "./pages/patient/Signup";
import PatientBuy from "./pages/patient/Buy";
import PatientLayout from "./pages/patient/Layout";
import PatientDashboard from "./pages/patient/Dashboard";
import PatientPolicy from "./pages/patient/PolicyDetail";
import ConsoleLogin from "./pages/console/Login";
import HospitalLogin from "./pages/hospital/Login";
import HospitalLayout from "./pages/hospital/Layout";
import HospitalHome from "./pages/hospital/Home";
import HospitalSubmit from "./pages/hospital/Submit";
import HospitalClaim from "./pages/hospital/Claim";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <LangProvider>
      <PortalMeta />
      <Routes>
        <Route path="/" element={<Landing />} />
        {/* Insurer console: one login per insurance provider */}
        <Route path="/console/login" element={<ConsoleLogin />} />
        <Route element={<Layout />}>
          <Route path="/console" element={<Dashboard />} />
          <Route path="/claims/:id" element={<Workspace />} />
        </Route>
        {/* Hospital portal */}
        <Route path="/hospital/login" element={<HospitalLogin />} />
        <Route path="/hospital" element={<HospitalLayout />}>
          <Route index element={<HospitalHome />} />
          <Route path="submit" element={<HospitalSubmit />} />
          <Route path="claims/:id" element={<HospitalClaim />} />
        </Route>
        {/* Patient portal: email/mobile + password, own policies and claims only */}
        <Route path="/patient/login" element={<PatientLogin />} />
        <Route path="/patient/signup" element={<PatientSignup />} />
        <Route path="/patient" element={<PatientLayout />}>
          <Route index element={<PatientDashboard />} />
          <Route path="buy" element={<PatientBuy />} />
          <Route path="policies/:policyNo" element={<PatientPolicy />} />
          <Route path="claims/:id" element={<PatientView portal />} />
        </Route>
        {/* Claim tracking without signing in (policy number + date of birth) */}
        <Route path="/track" element={<PatientLookup />} />
        <Route path="/track/:id" element={<PatientView />} />
      </Routes>
      </LangProvider>
    </BrowserRouter>
  </React.StrictMode>
);
