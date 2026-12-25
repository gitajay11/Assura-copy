import React, { Suspense, lazy } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "./index.css";

import { LangProvider } from "./lib/i18n";
import PortalMeta from "./components/PortalMeta";
import { Loading } from "./components/shared";

// Each portal's pages are downloaded only when that portal is opened. After a new release the old files are gone, so a tab
// left open reloads itself once to pick up the new ones.
window.addEventListener("vite:preloadError", (e) => {
  const last = Number(sessionStorage.getItem("assura_reloaded")) || 0;
  if (Date.now() - last < 30000) return;
  sessionStorage.setItem("assura_reloaded", String(Date.now()));
  e.preventDefault();
  window.location.reload();
});

const Layout = lazy(() => import("./components/Layout"));
const Landing = lazy(() => import("./pages/Landing"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Workspace = lazy(() => import("./pages/Workspace"));
const PatientLookup = lazy(() => import("./pages/PatientLookup"));
const PatientView = lazy(() => import("./pages/PatientView"));
const PatientLogin = lazy(() => import("./pages/patient/Login"));
const PatientSignup = lazy(() => import("./pages/patient/Signup"));
const PatientBuy = lazy(() => import("./pages/patient/Buy"));
const PatientLayout = lazy(() => import("./pages/patient/Layout"));
const PatientDashboard = lazy(() => import("./pages/patient/Dashboard"));
const PatientPolicy = lazy(() => import("./pages/patient/PolicyDetail"));
const PatientProfile = lazy(() => import("./pages/patient/Profile"));
const ConsoleLogin = lazy(() => import("./pages/console/Login"));
const HospitalLogin = lazy(() => import("./pages/hospital/Login"));
const HospitalLayout = lazy(() => import("./pages/hospital/Layout"));
const HospitalHome = lazy(() => import("./pages/hospital/Home"));
const HospitalSubmit = lazy(() => import("./pages/hospital/Submit"));
const HospitalClaim = lazy(() => import("./pages/hospital/Claim"));
const Legal = lazy(() => import("./pages/Legal"));
const NotFound = lazy(() => import("./pages/NotFound"));

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <LangProvider>
      <PortalMeta />
      <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        {/* Insurer console: one login per insurance provider */}
        <Route path="/console/login" element={<ConsoleLogin />} />
        <Route element={<Layout />}>
          <Route path="/console" element={<Dashboard />} />
          <Route path="/console/analytics" element={<Analytics />} />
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
          <Route path="profile" element={<PatientProfile />} />
          <Route path="policies/:policyNo" element={<PatientPolicy />} />
          <Route path="claims/:id" element={<PatientView portal />} />
        </Route>
        {/* Claim tracking without signing in (policy number + date of birth) */}
        <Route path="/track" element={<PatientLookup />} />
        <Route path="/track/:id" element={<PatientView />} />
        <Route path="/privacy" element={<Legal page="privacy" />} />
        <Route path="/terms" element={<Legal page="terms" />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      </Suspense>
      </LangProvider>
    </BrowserRouter>
  </React.StrictMode>
);
