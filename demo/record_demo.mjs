// Records the Assura demo walkthrough: real UI, highlight boxes on every action, and a timeline of narration clips.
//   .\make_demo.ps1          (does everything: seed data, narration audio, recording, merge into one MP4)
// This script alone writes out/assura_demo.webm and out/clips.json (when each narration line starts, in ms of video time).
// Part 1 = the four mandatory requirements of the case study. Part 2 = the full workflow in every scenario.
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const BASE = "http://localhost:5173";
const PK = path.resolve("..", "data", "packets");
const OUT = path.resolve("out");
fs.mkdirSync(OUT, { recursive: true });
const AUDIO = JSON.parse(fs.readFileSync(path.join(OUT, "audio", "manifest.json"), "utf-8"));   // id -> {file, dur}
const packet = (prefix, ...names) => {
  const dir = path.join(PK, fs.readdirSync(PK).find((d) => d.startsWith(prefix + "_")));
  return (names.length ? names : fs.readdirSync(dir).filter((f) => /\.(pdf|jpg)$/.test(f))).map((f) => path.join(dir, f));
};

const ACCOUNTS = {
  sunrise: ["assura@sunrise.com", "Sunrise#2026"], lotus: ["assura@lotuscare.com", "Lotus#2026"],
  medplus: ["assura@medplus.com", "Medplus#2026"],
  arogya: ["assura@arogyashield.com", "ArogyaShield#2026"], jeevan: ["assura@jeevancare.com", "JeevanCare#2026"],
  vikram: ["vikram.rao@example.com", "Vikram#2026"], kavita: ["kavita.joshi@example.com", "Kavita#2026"],
  anita: ["anita.deshmukh@example.com", "Anita#2026"], suresh: ["suresh.iyer@example.com", "Suresh#2026"],
};
const WHO = {
  sunrise: "Sunrise Multispeciality Hospital (hospital portal)", lotus: "Lotus Care Hospital (hospital portal)",
  medplus: "MedPlus City Hospital (hospital portal)", arogya: "Arogya Shield Health Insurance (insurer console)",
  jeevan: "Jeevan Care Insurance Co. (insurer console)", vikram: "Vikram Rao (patient portal)",
  kavita: "Kavita Joshi (patient portal)", anita: "Anita Deshmukh (patient portal)", suresh: "Suresh Iyer (patient portal)",
};

const browser = await chromium.launch({ channel: "msedge", headless: true });
const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, recordVideo: { dir: OUT, size: { width: 1280, height: 720 } } });

// Overlay drawn inside the page so it appears in the video: caption, cursor, and highlight boxes.
await context.addInitScript(() => {
  const boot = () => {
    if (document.getElementById("__cap")) return;
    const style = document.createElement("style");
    style.textContent = "@keyframes __pulse{0%,100%{box-shadow:0 0 0 4px var(--hc-a),0 0 14px var(--hc-b)}50%{box-shadow:0 0 0 9px var(--hc-a),0 0 28px var(--hc-b)}}";
    const cap = document.createElement("div");
    cap.id = "__cap";
    cap.style.cssText = "position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:2147483647;max-width:1100px;" +
      "background:rgba(15,23,42,.92);color:#fff;padding:10px 20px;border-radius:12px;font:600 17px 'Segoe UI',sans-serif;" +
      "text-align:center;pointer-events:none;box-shadow:0 6px 24px rgba(0,0,0,.35);line-height:1.35";
    const cur = document.createElement("div");
    cur.id = "__cur";
    cur.style.cssText = "position:fixed;width:22px;height:22px;border-radius:50%;background:rgba(239,68,68,.55);border:2px solid #fff;" +
      "z-index:2147483647;pointer-events:none;transform:translate(-50%,-50%);left:-50px;top:-50px;transition:transform .08s";
    const hl = document.createElement("div");
    hl.id = "__hl";
    hl.style.cssText = "position:fixed;display:none;z-index:2147483645;pointer-events:none;border-radius:10px;border:3px solid;" +
      "transition:left .2s,top .2s,width .2s,height .2s;animation:__pulse 1.1s ease-in-out infinite";
    const tag = document.createElement("div");
    tag.id = "__hlt";
    tag.style.cssText = "position:fixed;display:none;z-index:2147483646;pointer-events:none;color:#fff;font:700 13px 'Segoe UI',sans-serif;" +
      "padding:3px 10px;border-radius:6px;letter-spacing:.02em";
    document.documentElement.append(style, cap, hl, tag, cur);
    const show = () => { const t = sessionStorage.getItem("__cap"); cap.style.display = t ? "block" : "none"; cap.innerHTML = t || ""; };
    show();
    window.__setCap = (html) => { if (html) sessionStorage.setItem("__cap", html); else sessionStorage.removeItem("__cap"); show(); };
    // highlight box around a rectangle: orange = "I am about to click/type here", teal = "look at this"
    window.__hl = (x, y, w, h, label, color) => {
      const [main, a, b] = color === "teal" ? ["#14b8a6", "rgba(20,184,166,.28)", "rgba(20,184,166,.5)"] : ["#f97316", "rgba(249,115,22,.28)", "rgba(249,115,22,.55)"];
      const p = 5, vh = innerHeight - 20;
      const top = Math.max(4, y - p), bottom = Math.min(vh, y + h + p);   // keep tall sections inside the frame
      Object.assign(hl.style, { display: "block", left: x - p + "px", top: top + "px", width: w + 2 * p + "px", height: Math.max(20, bottom - top) + "px", borderColor: main });
      hl.style.setProperty("--hc-a", a); hl.style.setProperty("--hc-b", b);
      if (label) {
        tag.textContent = label; tag.style.background = main; tag.style.display = "block";
        tag.style.left = Math.max(4, x - p) + "px"; tag.style.top = Math.max(2, top - 26) + "px";
      } else tag.style.display = "none";
    };
    window.__hlOff = () => { hl.style.display = "none"; tag.style.display = "none"; };
    document.addEventListener("mousemove", (e) => { cur.style.left = e.clientX + "px"; cur.style.top = e.clientY + "px"; }, true);
    document.addEventListener("mousedown", () => { cur.style.transform = "translate(-50%,-50%) scale(1.8)"; }, true);
    document.addEventListener("mouseup", () => { cur.style.transform = "translate(-50%,-50%) scale(1)"; }, true);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
});

const page = await context.newPage();
page.setDefaultTimeout(30000);
const T0 = Date.now();
const chapters = [];
const clips = [];                 // narration timeline: { id, start } in ms of video time
let speechEnd = 0;                // video time (ms) at which the current narration line ends
const now = () => Date.now() - T0;
const log = (m) => console.log(`[${(now() / 1000).toFixed(0).padStart(4)}s] ${m}`);
const sleep = (ms) => page.waitForTimeout(ms);

/** Start a narration line. Never overlaps the previous one; returns immediately so the actions run while it speaks. */
async function say(id) {
  if (!AUDIO[id]) throw new Error(`no narration audio for "${id}" (run make_audio.py)`);
  const wait = speechEnd - now();
  if (wait > 0) await sleep(wait + 350);
  clips.push({ id, start: now() });
  speechEnd = now() + AUDIO[id].dur * 1000;
}
/** Let the current line finish (the picture stays on what is being explained), then clear any highlight. */
async function afterSpeech(extra = 500) {
  const wait = speechEnd - now();
  if (wait > 0) await sleep(wait + extra);
  await unmark();
}

async function cap(tag, text) {
  const html = tag || text ? `<span style="color:#5eead4;font-weight:700">${tag}</span>${text ? " &nbsp;" + text : ""}` : "";
  await page.evaluate((h) => window.__setCap && window.__setCap(h), html).catch(() => {});
}
async function chapter(title) {
  chapters.push(`${new Date(now()).toISOString().slice(14, 19)}  ${title}`);
  log(`== ${title}`);
}
async function card(title, sub, id) {   // full-screen title card, with its narration
  await page.evaluate(() => window.__setCap && window.__setCap("")).catch(() => {});
  await page.setContent(`<body style="margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;
    background:linear-gradient(135deg,#0f766e,#0e7490);color:#fff;font-family:'Segoe UI',sans-serif;text-align:center;padding:0 80px">
    <div style="font-size:54px;font-weight:800;margin-bottom:18px">${title}</div>
    <div style="font-size:26px;opacity:.92;line-height:1.45;max-width:1000px">${sub}</div></body>`);
  await sleep(700);
  await say(id);
  await afterSpeech(800);
}

// ---------------------------------------------------------------- highlight + interaction helpers
async function mark(loc, label, color = "orange") {
  const b = await loc.first().boundingBox();
  if (b) await page.evaluate(([b, label, color]) => window.__hl && window.__hl(b.x, b.y, b.width, b.height, label, color), [b, label, color]).catch(() => {});
}
async function unmark() { await page.evaluate(() => window.__hlOff && window.__hlOff()).catch(() => {}); }

/** Highlight, glide the cursor there, click. The box is what tells the viewer "this is what is being pressed". */
async function tap(loc, label = "Click") {
  const l = loc.first();
  await l.scrollIntoViewIfNeeded();
  await sleep(200);
  await mark(l, label);
  const b = await l.boundingBox();
  if (b) await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 24 });
  await sleep(650);
  await l.click();
  await sleep(300);
  await unmark();
}
async function typeInto(loc, text, label = "Type") {
  const l = loc.first();
  await mark(l, label);
  await l.click();
  await l.pressSequentially(text, { delay: 38 });
  await sleep(300);
  await unmark();
}
/** Scroll a section to the top and put a teal "look here" box around it. */
async function look(loc, label = "", ms = 600) {
  const l = loc.first();
  await l.waitFor();
  await l.evaluate((el) => el.scrollIntoView({ behavior: "smooth", block: "start" }));
  await sleep(1100);
  await mark(l, label, "teal");
  await sleep(ms);
}
async function top() { await unmark(); await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" })); await sleep(900); }
const section = (title) => page.locator("div.rounded-xl").filter({ has: page.getByText(title, { exact: true }) }).first();

async function step(name, fn) {
  try { await fn(); } catch (e) {
    log(`!! step failed: ${name}: ${String(e.message).split("\n")[0]}`);
    await page.screenshot({ path: path.join(OUT, `FAIL_${name.replace(/\W+/g, "_")}.png`) }).catch(() => {});
  }
}

// ---------------------------------------------------------------- sign-ins (real login forms)
async function login(kind, who, captionText) {
  const [id, pw] = ACCOUNTS[who];
  await page.goto(BASE + "/");
  await page.evaluate(() => localStorage.clear());
  const url = { hospital: "/hospital/login", insurer: "/console/login", patient: "/patient/login" }[kind];
  await page.goto(BASE + url);
  await cap("", captionText || `Signing in: ${WHO[who]}`);
  await sleep(900);
  await typeInto(page.locator("input").first(), id, "Login id");
  await typeInto(page.locator('input[type="password"]'), pw, "Password");
  await tap(page.getByRole("button", { name: "Sign in", exact: true }), "Sign in");
  await page.waitForURL(new RegExp(url.replace("/login", "") + "$"), { timeout: 20000 });
  await sleep(1200);
}
const hospital = (who, text) => login("hospital", who, text);
const insurer = (who, text) => login("insurer", who, text);
const patient = (who, text) => login("patient", who, text);

// ---------------------------------------------------------------- hospital: raise a claim
async function raiseClaim({ type = "discharge", provider, policy, files, onVerified }) {
  await tap(page.getByRole("link", { name: /New claim/ }), "New claim");
  await sleep(900);
  if (type === "preauth") await tap(page.getByRole("button", { name: /^Pre-authorization/ }), "Pre-authorization");
  const sel = page.locator("select").first();
  await mark(sel, "Insurance provider");
  await sel.selectOption(provider);
  await sleep(900);
  await typeInto(page.locator('input:not([type="file"])'), policy, "Policy number");
  await page.getByText("Policy found").waitFor();
  await sleep(1300);
  if (onVerified) await onVerified();
  await mark(page.getByText("Drop files here or click to browse"), `Upload ${files.length} file${files.length > 1 ? "s" : ""}`);
  await page.setInputFiles('input[type="file"]', files);
  await sleep(2200);
  await unmark();
  await tap(page.getByRole("button", { name: /^Submit/ }), "Submit");
  await page.waitForURL(/\/hospital\/claims\/\d+/, { timeout: 240000 });
  await sleep(1500);
}
const openClaimRow = async (loc, label = "Open claim") => {
  // the console list is paginated: if the row is not on this page, search for it first (and show that)
  if (loc._t && (await loc.count()) === 0) {
    const box = page.getByPlaceholder(/^Search patient/);
    if (await box.count()) { await typeInto(box, loc._t[0], "Search"); await sleep(1200); }
  }
  await tap(loc, label);
  await page.waitForURL(/\/claims\/\d+/, { timeout: 20000 });   // console /claims/ID or hospital /hospital/claims/ID
  await page.waitForSelector("h1");
  await sleep(1100);
};
const rowOf = (...texts) => { const l = texts.reduce((l, t) => l.filter({ hasText: t }), page.getByRole("row")); l._t = texts; return l; };
const back = async () => { await page.goBack(); await sleep(1200); };

// ================================================================ START
await card("Assura", "AI cashless claims, discharge and claim-status copilot<br><span style='font-size:20px;opacity:.8'>Synthetic data · the AI recommends, a human decides</span>", "title");
await card("Part 1", "The four mandatory requirements<br><span style='font-size:22px;opacity:.85'>1 Extract key fields · 2 Coverage with the exact clause · 3 Missing documents and billing anomalies · 4 Status view and reviewer screen</span>", "part1");

// ---------------------------------------------------------------- REQUIREMENT 1
await chapter("REQ 1 - Extract key fields from a claim packet (bills, discharge summary, policy)");
await step("req1", async () => {
  await say("r1_login");
  await hospital("sunrise", "Requirement 1 · a hospital signs in to its own portal");
  await afterSpeech();
  await cap("REQ 1", "The hospital raises a claim: provider, policy number (verified live), then the packet");
  await say("r1_form");
  await raiseClaim({ provider: "arogya", policy: "ASR-HLT-23-0118", files: packet("p18"),
    onVerified: async () => { await say("r1_upload"); await cap("REQ 1", "Seven documents in mixed formats: PDFs and a photographed handwritten prescription"); await sleep(1500); } });
  await cap("REQ 1", "Read automatically: documents classified, fields extracted, status moves to the reviewer");
  await say("r1_processed");
  await afterSpeech();
  await say("r1_console");
  await insurer("arogya", "The insurer's reviewer signs in to the provider's console");
  await openClaimRow(rowOf("Rahul Verma"));
  await afterSpeech();
  await cap("REQ 1", "Reviewer screen: recommendation, confidence and explanation. The AI recommends, it never finalizes");
  await say("r1_rec");
  await look(section("AI recommendation"), "AI recommendation");
  await afterSpeech();
  await cap("REQ 1", "Key fields extracted from the packet, each with its own confidence");
  await say("r1_fields");
  await look(page.getByText("Extracted data", { exact: true }), "Extracted fields");
  await afterSpeech();
  await cap("REQ 1", "Every bill line extracted with its category; prescription and lab report read too");
  await say("r1_lines");
  await unmark();
  await page.evaluate(() => window.scrollBy({ top: 380, behavior: "smooth" }));
  await sleep(1200);
  await afterSpeech();
  await top();
});

// ---------------------------------------------------------------- REQUIREMENT 2
await chapter("REQ 2 - Check coverage against policy rules, citing the exact clause");
await step("req2", async () => {
  await say("r2_hosp");
  await hospital("lotus", "Requirement 2 · another hospital raises a claim with a private room above the cap");
  await cap("REQ 2", "Lotus Care raises a discharge claim: private room at Rs. 8,000 a day");
  await raiseClaim({ provider: "arogya", policy: "ASR-HLT-22-0107", files: packet("p07") });
  await afterSpeech();
  await insurer("arogya");
  await openClaimRow(rowOf("Rohan Mehta"));
  await cap("REQ 2", "Recommendation: partial payment, Rs. 65,067 of Rs. 102,630");
  await say("r2_rec");
  await look(section("AI recommendation"), "Partial payment");
  await afterSpeech();
  await cap("REQ 2", "Every deduction names its policy clause");
  await say("r2_breakdown");
  await look(section("Payable breakdown"), "Payable breakdown");
  await afterSpeech();
  await say("r2_rules");
  await cap("REQ 2", "Twelve policy rules are checked. Failing rules come first, each with its clause");
  await look(page.getByText("Policy rules (each cites its clause)"), "12 rules");
  await afterSpeech();
  await say("r2_c51");
  await tap(page.getByRole("button", { name: "clause 5.1" }), "Open clause 5.1");
  await cap("REQ 2", "Clause 5.1 quoted exactly from the policy document");
  await afterSpeech();
  await say("r2_c52");
  await tap(page.getByRole("button", { name: "clause 5.2" }), "Open clause 5.2");
  await cap("REQ 2", "Clause 5.2: proportionate deduction. The rules engine applies it, not the LLM");
  await afterSpeech();
  await top();
});

// ---------------------------------------------------------------- REQUIREMENT 3
await chapter("REQ 3 - Flag missing documents and billing anomalies");
await step("req3", async () => {
  await say("r3_hosp");
  await hospital("medplus", "Requirement 3 · MedPlus submits a packet that is missing the discharge summary");
  await cap("REQ 3", "MedPlus City raises a claim but forgets the discharge summary");
  await raiseClaim({ provider: "jeevan", policy: "ASR-HLT-22-0119",
    files: packet("p19", "bill.pdf", "id_proof.pdf", "preauth_form.pdf", "prescription.pdf") });
  await afterSpeech();
  await cap("REQ 3", "Completeness check: the claim stops at once and asks the hospital for the missing document");
  await say("r3_stops");
  await look(page.getByText("Action required", { exact: true }), "Missing document");
  await afterSpeech();
});
await step("req3-upload", async () => {
  await say("r3_resume");
  await cap("REQ 3", "The hospital uploads the missing discharge summary and the claim resumes by itself");
  await mark(page.locator('input[type="file"]'), "Upload the missing file");
  await page.setInputFiles('input[type="file"]', packet("p19", "discharge_summary.pdf"));
  await sleep(1800);
  await tap(page.getByRole("button", { name: /Upload and re-review/ }), "Upload and re-review");
  await page.getByText("Nothing is needed from you right now").waitFor({ timeout: 120000 });
  await afterSpeech();
  await insurer("jeevan", "The reviewer opens the claim that was just completed");
  await openClaimRow(rowOf("Sana Qureshi"));
  await cap("REQ 3", "Billing anomaly: Inj. Meropenem is billed (Rs. 2,850) but is not on the prescription");
  await say("r3_flag");
  await look(page.getByText(/^Flags \(/), "Billing anomaly");
  await afterSpeech();
  await top();
  await back();
  await cap("REQ 3", "Duplicate billing: the same lab test and drug are billed twice");
  await openClaimRow(rowOf("Pooja Singh"));
  await say("r3_dup");
  await look(page.getByText(/^Flags \(/), "Duplicate lines");
  await afterSpeech();
  await say("r3_dup2");
  await cap("REQ 3", "Deducted under clause 8.2 and itemised in the payable breakdown");
  await look(section("Payable breakdown"), "Clause 8.2");
  await afterSpeech();
  await top();
});

// ---------------------------------------------------------------- REQUIREMENT 4
await chapter("REQ 4 - Claim status view (owner, pending action, delay reason) and the reviewer screen");
await step("req4-status", async () => {
  await insurer("jeevan", "Requirement 4 · claim status: who holds each claim and what is pending");
  await cap("REQ 4", "Console list: status, current owner and pending action for every claim");
  await say("r4_list");
  await look(page.getByRole("table"), "Owner and pending action");
  await afterSpeech();
  await openClaimRow(rowOf("Vikram Rao"));
  await cap("REQ 4", "Delay reason: stuck with the hospital past its deadline, and it says why");
  await say("r4_delay");
  await mark(page.getByText(/Overdue by/), "Delay reason", "teal");
  await afterSpeech();
  await patient("vikram", "The patient sees the same journey in plain language");
  await cap("REQ 4", "Patient portal: who is holding the claim, what is pending and why it is late");
  await say("r4_patient");
  await sleep(1500);
  await tap(page.getByRole("button", { name: /Track claim/ }), "Track claim");
  await page.waitForSelector("h1");
  await sleep(1200);
  await look(page.getByText(/taking longer than usual/), "Overdue notice");
  await afterSpeech();
  await say("r4_patient2");
  await look(section("Where your claim is"), "Claim tracker");
  await afterSpeech();
  await hospital("sunrise", "…and the hospital sees what it owes");
  await openClaimRow(rowOf("Vikram Rao"));
  await cap("REQ 4", "Hospital view: the same delay reason and an action card for the missing documents");
  await say("r4_hosp");
  await look(page.getByText(/Overdue by/), "Delay reason");
  await afterSpeech();
});
await step("req4-decide", async () => {
  await insurer("arogya", "Reviewer screen: approve, query or reject. First, approve");
  await openClaimRow(rowOf("Rohan Mehta"));
  await say("r4_approve");
  await look(section("Your decision"), "Reviewer decision");
  await afterSpeech();
  await cap("REQ 4", "APPROVE: the AI's partial payment of Rs. 65,067 is accepted by the human reviewer");
  await tap(page.getByRole("button", { name: /^Approve/ }), "Approve");
  // risk is above 40%, so the screen asks for a second confirmation before anything happens
  await page.getByRole("button", { name: /Yes, approve anyway/ }).waitFor({ timeout: 5000 });
  await cap("REQ 4", "Risk is 60%, above 40%: \"are you sure?\" with the reasons, before anything is approved");
  await say("r4_risk");
  await sleep(2500);
  await mark(page.getByRole("dialog"), "Second confirmation", "teal");
  await afterSpeech(700);
  await tap(page.getByRole("button", { name: /Yes, approve anyway/ }), "Confirm");
  await sleep(2500);
  await say("r4_approved");
  await cap("REQ 4", "Approved. The decision and the confirmation are in the audit trail");
  await look(page.getByText("Audit trail", { exact: true }), "Audit trail");
  await afterSpeech();
  await top();
  await tap(page.getByRole("link", { name: /Review queue/ }), "Review queue");
  await sleep(1200);
  await openClaimRow(rowOf("Lakshmi Venkatesh"));
  await cap("REQ 4", "QUERY: a 7-night stay for gallbladder surgery with no documented reason");
  await say("r4_query");
  await look(page.getByText(/^Flags \(/), "Stay-length flag");
  await afterSpeech();
  await look(section("Your decision"), "Reviewer decision");
  await typeInto(page.getByPlaceholder("Question for the hospital (for a query)"), "Please explain the 7-night stay and share the day-wise treatment notes.", "Question for the hospital");
  await sleep(900);
  await tap(page.getByRole("button", { name: "Raise query to hospital" }), "Raise query");
  await sleep(2500);
  await cap("REQ 4", "The query goes to the hospital; the claim's owner changes to Hospital");
  await say("r4_query2");
  await top();
  await mark(page.getByText(/Owner: Hospital/), "Owner: Hospital", "teal");
  await afterSpeech();
});
await step("req4-reject", async () => {
  await insurer("jeevan");
  await openClaimRow(rowOf("Imran Sheikh"));
  await cap("REQ 4", "REJECT: diabetic ketoacidosis inside the 36-month pre-existing-condition wait");
  await say("r4_reject");
  await look(page.getByText("Policy rules (each cites its clause)"), "Waiting period");
  await afterSpeech();
  await look(section("Your decision"), "Reviewer decision");
  await say("r4_note");
  await typeInto(page.getByPlaceholder(/Plain words for the patient/), "Your policy is under 36 months old and diabetes was declared as pre-existing, so this admission falls inside the waiting period.", "Note for the patient");
  await cap("REQ 4", "A plain-words explanation for the patient, shown in the patient and hospital portals");
  await afterSpeech();
  await tap(page.getByRole("button", { name: "Reject", exact: true }), "Reject");
  await sleep(2500);
  await top();
});

// ================================================================ PART 2
await card("Part 2", "The complete workflow in every scenario<br><span style='font-size:22px;opacity:.85'>Settlement · query response · pre-authorization · rejection explained · fraud, billing and clinical checks · one patient, two insurers · the patient portal</span>", "part2");

await chapter("W1 - Settlement and what the hospital sees");
await step("w1", async () => {
  await insurer("arogya", "Workflow 1 · from approval to settlement");
  await openClaimRow(rowOf("Rohan Mehta"));
  await say("w1_settle");
  await tap(page.getByRole("button", { name: "Release settlement" }), "Release settlement");
  await sleep(2500);
  await cap("W1", "Settled. The claim journey is complete");
  await afterSpeech();
  await hospital("lotus", "The hospital sees the outcome");
  await openClaimRow(rowOf("Rohan Mehta"));
  await cap("W1", "Hospital view: what the insurer pays, what to collect from the patient, and why");
  await say("w1_hosp");
  await look(section("Settlement"), "Settlement split");
  await afterSpeech();
});

await chapter("W2 - Hospital answers a reviewer's query");
await step("w2", async () => {
  await say("w2");
  await cap("W2", "Back to the query raised earlier on the 7-night stay");
  await tap(page.getByRole("link", { name: /Dashboard/ }), "Dashboard");
  await sleep(1200);
  await openClaimRow(rowOf("Lakshmi Venkatesh"));
  await cap("W2", "The hospital sees the reviewer's question and uploads the supporting document");
  await look(page.getByText("Action required", { exact: true }), "Reviewer's question");
  await mark(page.locator('input[type="file"]'), "Upload the document", "orange");
  await page.setInputFiles('input[type="file"]', packet("p13", "discharge_summary.pdf"));
  await sleep(1500);
  await tap(page.getByRole("button", { name: /Upload and re-review/ }), "Upload and re-review");
  await page.getByText("Nothing is needed from you right now").waitFor({ timeout: 120000 });
  await cap("W2", "Re-reviewed automatically and back in the reviewer's queue");
  await afterSpeech();
});

await chapter("W3 - Pre-authorization before admission");
await step("w3", async () => {
  await hospital("sunrise", "Workflow 3 · pre-authorization, the faster-approval path before admission");
  await say("w3_form");
  await cap("W3", "Pre-authorization: only the pre-auth form and ID are mandatory; prescription and lab report support necessity");
  await raiseClaim({ type: "preauth", provider: "jeevan", policy: "ASR-HLT-24-0121", files: packet("q01") });
  await afterSpeech();
  await insurer("jeevan");
  await openClaimRow(rowOf("Divya Menon"));
  await cap("W3", "Same coverage rules on the estimated cost: a cashless limit of Rs. 86,000");
  await say("w3_rev");
  await look(section("Cashless limit (estimate-based)"), "Cashless limit");
  await afterSpeech();
  await say("w3_auth");
  await look(section("Your decision"), "Reviewer decision");
  await tap(page.getByRole("button", { name: /^Authorize/ }), "Authorize");
  await sleep(2500);
  await cap("W3", "Authorized. Five stages... no, four: no settlement stage for a pre-authorization");
  await top();
  await afterSpeech();
});

await chapter("W4 - A rejection explained to the patient and the hospital");
await step("w4", async () => {
  await patient("kavita", "Workflow 4 · a rejected claim, explained");
  await cap("W4", "The patient's dashboard groups claims as Active, Completed and Rejected");
  await say("w4_patient");
  await sleep(1500);
  await afterSpeech();
  await tap(page.getByRole("button", { name: /Track claim/ }), "Track claim");
  await page.waitForSelector("h1");
  await say("w4_reason");
  await look(page.getByText("Why your claim could not be approved"), "Why it was rejected");
  await cap("W4", "The reviewer's own note, the rule that applied, and the exact policy clause");
  await afterSpeech();
  await say("w4_docs");
  await look(page.getByText(/^Documents submitted/), "Documents");
  await afterSpeech();
  await hospital("sunrise");
  await openClaimRow(rowOf("Kavita Joshi"));
  await say("w4_hosp");
  await look(page.getByText("Why this claim was rejected"), "Same reasons");
  await cap("W4", "The hospital sees the same reasons, so it can tell the patient or resubmit");
  await afterSpeech();
});

await chapter("W5 - The fraud, billing and clinical checks");
const tour = async (who, items) => {
  await insurer(who);
  for (const [name, id, text, anchor] of items) {
    await cap("W5", `Next scenario: ${name}`);
    await page.goto(BASE + "/console");
    await sleep(900);
    await openClaimRow(rowOf(name));
    await cap("W5", text);
    await say(id);
    await look(anchor ? page.getByText(anchor) : page.getByText(/^Flags \(/), "Look here");
    await afterSpeech();
  }
};
await step("w5-intro", async () => { await say("w5_intro"); await cap("W5", "The fraud, billing and clinical checks"); await afterSpeech(); });
await step("w5a", async () => {
  await tour("arogya", [
    ["Manoj Gupta", "w5_manoj", "Inflated billing: pharmacy items far above benchmark prices", /^Flags \(/],
    ["Arjun Reddy", "w5_arjun", "Out-of-network hospital: routed to reimbursement, not rejected (clause 6.1)", "Policy rules (each cites its clause)"],
    ["Imran Ali", "w5_imran", "Document mismatch: policy schedule vs the insurer's own record", /^Flags \(/],
    ["Farah Khan", "w5_farah", "Length of stay checked against a clinical guideline table", /^Flags \(/],
  ]);
});
await step("w5b", async () => {
  await tour("jeevan", [
    ["Neha Kapoor", "w5_neha", "Medical necessity checked against clinical guideline LOS001", /^Flags \(/],
    ["Rajesh Kumar Sharma", "w5_rajesh", "Mismatch: bill and discharge summary name different patients and ages", /^Flags \(/],
    ["Deepak Verma", "w5_deepak", "A scanned, rotated, noisy bill is read by vision, with capped confidence", "AI recommendation"],
  ]);
});

await chapter("W6 - One patient, two insurers: a clean claim and a red-flagged claim");
await step("w6", async () => {
  await insurer("jeevan", "Workflow 6 · Anita's second policy, with Jeevan Care");
  await page.goto(BASE + "/console?q=anita");
  await sleep(1200);
  await cap("W6", "Anita Deshmukh also holds a Jeevan Care policy: two claims, from two hospitals");
  await say("w6_intro");
  await look(page.getByRole("table"), "Two claims, one policy");
  await afterSpeech();
  await openClaimRow(rowOf("Anita", "Sunrise"));
  await cap("W6", "Sunrise: clean. Every rule passes, all seven documents agree, risk 11%");
  await say("w6_clean");
  await look(section("AI recommendation"), "Clean claim");
  await afterSpeech();
  await say("w6_approve");
  await look(section("Your decision"), "Reviewer decision");
  await tap(page.getByRole("button", { name: /^Approve/ }), "Approve (no extra step)");
  await sleep(2500);
  await cap("W6", "Approved with no confirmation needed: low risk");
  await afterSpeech();
  await top();
  await page.goto(BASE + "/console?q=anita");
  await sleep(1200);
  await openClaimRow(rowOf("Anita", "Lotus"));
  await cap("W6", "Lotus: red. 7-night stay, duplicate line, three inflated drug prices, risk 80%");
  await say("w6_red");
  await look(page.getByText(/^Flags \(/), "Four red flags");
  await afterSpeech();
  await say("w6_red2");
  await look(section("Your decision"), "Reviewer decision");
  await tap(page.getByRole("button", { name: /^Approve/ }), "Approve?");
  await page.getByRole("button", { name: /Yes, approve anyway/ }).waitFor({ timeout: 5000 });
  await cap("W6", "High risk: the system asks for a second confirmation. Going back leaves the claim untouched");
  await sleep(2500);
  await mark(page.getByRole("dialog"), "Second confirmation", "teal");
  await sleep(2500);
  await tap(page.getByRole("button", { name: "Go back" }), "Go back");
  await afterSpeech();
});

await chapter("W7 - The patient portal");
await step("w7", async () => {
  await patient("anita", "Workflow 7 · the patient portal");
  await cap("W7", "Two policies, one with each insurer, and every claim in one place");
  await say("w7_anita");
  await sleep(1500);
  await look(page.getByText("My policies"), "Two policies");
  await afterSpeech();
  await page.goto(BASE + "/patient/claims/1");          // the clean appendectomy still with the reviewer
  await page.waitForSelector("h1");
  await sleep(1500);
  await cap("W7", "A clearly labelled estimate before the reviewer decides");
  await say("w7_est");
  await look(page.getByText(/estimate/i), "Estimate, not a decision");
  await afterSpeech();
  await patient("suresh");
  await cap("W7", "A completed claim: approved and settled, with the co-pay explained");
  await say("w7_suresh");
  await sleep(2500);
  await look(page.getByText(/Completed claims/), "Completed");
  await afterSpeech();
  await say("w7_track");
  await tap(page.getByRole("link", { name: /Track my claim/ }), "Track my claim");
  await sleep(1500);
  await cap("W7", "Anyone can also track a claim without signing in: policy number and date of birth");
  await afterSpeech();
});

await card("Assura", "Extraction · coverage with clauses · missing documents and billing anomalies · status with owner, pending action and delay reason · reviewer approve, query, reject · pre-authorization · medical necessity · audit trail<br><span style='font-size:20px;opacity:.8'>The AI recommends. A human decides.</span>", "end");

// ---------------------------------------------------------------- finish
await chapter("END");
fs.writeFileSync(path.join(OUT, "chapters.txt"), chapters.join("\n") + "\n");
fs.writeFileSync(path.join(OUT, "clips.json"), JSON.stringify(clips, null, 1));
const video = page.video();
await context.close();
await browser.close();
fs.copyFileSync(await video.path(), path.join(OUT, "assura_demo.webm"));
log(`video saved: ${path.join(OUT, "assura_demo.webm")} (${clips.length} narration clips)`);
