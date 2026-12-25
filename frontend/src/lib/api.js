// Two independent sign-ins: hospital portal and insurer console. Each keeps its own token.
const makeAuth = (key) => ({
  get() {
    try {
      return JSON.parse(localStorage.getItem(key)) || null;
    } catch {
      return null;
    }
  },
  set: (v) => localStorage.setItem(key, JSON.stringify(v)),
  clear: () => localStorage.removeItem(key),
});
export const auth = makeAuth("assura_hospital_auth");           // hospital portal
export const insurerAuth = makeAuth("assura_insurer_auth");     // insurer console
export const patientAuth = makeAuth("assura_patient_auth");     // patient portal
const STORES = { hospital: auth, insurer: insurerAuth, patient: patientAuth };

// Where the FastAPI backend lives. In dev (and behind any reverse proxy) it is "/api"; for a hosted frontend set
// VITE_API_URL at build time to the backend's address, e.g. https://assura-api.onrender.com (no trailing slash).
const BASE = (import.meta.env.VITE_API_URL || "/api").replace(/\/+$/, "");

async function req(path, opts = {}, { authed = "" } = {}) {
  const headers = { ...(opts.headers || {}) };
  if (authed) {
    const a = STORES[authed].get();
    if (a?.token) headers.Authorization = `Bearer ${a.token}`;
  }
  const r = await fetch(BASE + path, { ...opts, headers });
  if (!r.ok) {
    let msg = r.statusText;
    try {
      msg = (await r.json()).detail || msg;
    } catch {}
    if (authed && r.status === 401) {
      STORES[authed].clear();   // token expired or invalid: send the user back to that portal's sign-in page
      window.dispatchEvent(new CustomEvent("assura-auth-lost", { detail: { role: authed } }));
    }
    const err = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
    err.status = r.status;
    throw err;
  }
  return r.json();
}

const form = (files, extra = {}) => {
  const fd = new FormData();
  [...files].forEach((f) => fd.append("files", f));
  Object.entries(extra).forEach(([k, v]) => fd.append(k, v));
  return { method: "POST", body: fd };
};
const json = (body) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

// protected documents can't be opened with a plain link (no token), so fetch them as a blob and open that
async function openDocument(role, url) {
  const a = STORES[role].get();
  const r = await fetch(url, { headers: { Authorization: `Bearer ${a?.token}` } });
  if (!r.ok) throw new Error("Could not open the document");
  window.open(URL.createObjectURL(await r.blob()), "_blank");
}

// fetch a protected file and save it on the device under the given name
async function saveFile(role, path, name) {
  const { url } = await documentBlob(role, BASE + path);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);     // phones may still be reading it
}

// the same protected file as an object URL for the in-page viewer (the viewer revokes it)
async function documentBlob(role, url) {
  const a = STORES[role].get();
  const r = await fetch(url, { headers: { Authorization: `Bearer ${a?.token}` } });
  if (!r.ok) throw new Error("Could not open the document");
  const b = await r.blob();
  return { url: URL.createObjectURL(b), type: b.type };
}

const I = { authed: "insurer" };
const H = { authed: "hospital" };
const P = { authed: "patient" };

export const api = {
  // ---- insurer console (insurer token required; everything is scoped to the signed-in provider)
  insurerLogin: (login_id, password) => req("/insurer/login", json({ login_id, password })),
  claims: () => req("/claims", {}, I),
  claim: (id) => req(`/claims/${id}`, {}, I),
  demoPackets: () => req("/demo/packets", {}, I),
  submitDemo: (pid) => req(`/demo/packets/${pid}/submit`, { method: "POST" }, I),
  addDocs: (id, files) => req(`/claims/${id}/documents`, form(files), I),
  decide: (id, body) => req(`/claims/${id}/decision`, json(body), I),
  settle: (id) => req(`/claims/${id}/settle`, { method: "POST" }, I),
  openInsurerDocument: (cid, did) => openDocument("insurer", `${BASE}/claims/${cid}/documents/${did}/file`),
  // the same protected file, as an object URL the workspace can show inline (caller revokes it)
  insurerDocumentBlob: async (cid, did) => {
    const a = insurerAuth.get();
    const r = await fetch(`${BASE}/claims/${cid}/documents/${did}/file`, { headers: { Authorization: `Bearer ${a?.token}` } });
    if (!r.ok) throw new Error("Could not load the document");
    const b = await r.blob();
    return { url: URL.createObjectURL(b), type: b.type };
  },

  insurerAnalytics: (days) => req(`/insurer/analytics${days ? `?days=${days}` : ""}`, {}, I),
  notifications: (role) => req({ insurer: "/insurer/notifications", hospital: "/hospital/notifications", patient: "/patient/me/notifications" }[role], {}, { authed: role }),
  insurerAppealBlob: (cid, name) => documentBlob("insurer", `${BASE}/claims/${cid}/appeal-files/${encodeURIComponent(name)}`),

  // ---- hospital portal (hospital token required)
  hospitalLogin: (login_id, password) => req("/hospital/login", json({ login_id, password })),
  providers: () => req("/providers"),
  policyCheck: (provider, policy_no) => req("/hospital/policy-check", json({ provider, policy_no }), H),
  hospitalClaims: () => req("/hospital/claims", {}, H),
  hospitalClaim: (id) => req(`/hospital/claims/${id}`, {}, H),
  hospitalSubmit: (files, provider, policy_no, claim_type = "discharge") =>
    req("/hospital/claims", form(files, { provider, policy_no, claim_type }), H),
  hospitalAddDocs: (id, files) => req(`/hospital/claims/${id}/documents`, form(files), H),
  hospitalSamples: () => req("/hospital/samples", {}, H),
  hospitalSubmitSample: (pid) => req(`/hospital/samples/${pid}/submit`, { method: "POST" }, H),
  hospitalDocumentBlob: (cid, did) => documentBlob("hospital", `${BASE}/hospital/documents/${cid}/${did}`),
  openHospitalDocument: (cid, did) => openDocument("hospital", `${BASE}/hospital/documents/${cid}/${did}`),

  // ---- patient portal (email or mobile + password; scoped to the patient's own policies)
  patientLogin: (identifier, password) => req("/patient/login", json({ identifier, password })),
  patientSignup: (body) => req("/patient/signup", json(body)),
  patientPlans: (dob) => req(`/patient/plans${dob ? `?dob=${encodeURIComponent(dob)}` : ""}`, {}, P),
  downloadPlanBrochure: (plan, age) => saveFile("patient", `/patient/plans/brochure?plan=${encodeURIComponent(plan)}${age ? `&age=${age}` : ""}`, `${plan.replace(/ /g, "-")}-brochure.pdf`),
  downloadPolicy: (no) => saveFile("patient", `/patient/me/policies/${encodeURIComponent(no)}/document`, `${no}.pdf`),
  patientPlanDetails: (plan) => req(`/patient/plans/details?plan=${encodeURIComponent(plan)}`, {}, P),
  patientBuyPolicy: (body) => req("/patient/me/policies", json(body), P),
  patientAsk: (question, lang, history = []) => req("/patient/me/assistant", json({ question, lang, history }), P),
  patientTranscribe: (blob, lang, filename) => {
    const fd = new FormData();
    fd.append("audio", blob, filename);
    fd.append("lang", lang);
    return req("/patient/me/assistant/transcribe", { method: "POST", body: fd }, P);
  },
  patientMe: () => req("/patient/me", {}, P),
  patientMailLanguage: (lang) => req("/patient/me/mail-language", { ...json({ lang }), method: "PUT" }, P),
  patientMyPolicy: (no) => req(`/patient/me/policies/${encodeURIComponent(no)}`, {}, P),
  patientMyClaims: () => req("/patient/me/claims", {}, P),
  patientMyClaim: (id) => req(`/patient/me/claims/${id}`, {}, P),
  patientAppeal: (id, reason, files) => req(`/patient/me/claims/${id}/appeal`, form(files, { reason }), P),
  patientAppealBlob: (cid, name) => documentBlob("patient", `${BASE}/patient/me/claims/${cid}/appeal-files/${encodeURIComponent(name)}`),
  patientDocumentBlob: (cid, name) => documentBlob("patient", `${BASE}/patient/me/claims/${cid}/files/${encodeURIComponent(name)}`),
  openPatientDocument: (cid, name) => openDocument("patient", `${BASE}/patient/me/claims/${cid}/files/${encodeURIComponent(name)}`),

  // ---- claim tracking without signing in (policy number + date of birth)
  patientLookup: async (policy_no, dob) => {
    const found = await req("/patient/lookup", json({ policy_no, dob }));
    found.forEach((c) => sessionStorage.setItem(`assura_track_${c.id}`, c.access));   // lets /track/:id open them
    return found;
  },
  // the status page needs proof of entitlement: the lookup's token, or whoever is signed in (e.g. the insurer's "Patient view")
  patientClaim: async (id) => {
    const tokens = [sessionStorage.getItem(`assura_track_${id}`), ...[patientAuth, insurerAuth, auth].map((a) => a.get()?.token)].filter(Boolean);
    let last;
    for (const token of tokens.length ? tokens : [""]) {
      try {
        return await req(`/patient/claims/${id}`, token ? { headers: { Authorization: `Bearer ${token}` } } : {});
      } catch (e) {
        if (![401, 403, 404].includes(e.status)) throw e;
        last = e;
      }
    }
    throw last;
  },
};
