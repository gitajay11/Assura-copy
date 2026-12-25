// Tiny i18n: the English text is the key, so screens read naturally and anything not translated falls back to English.
//   t("Sign in")                          -> translated text
//   t("Hello, {name}", { name: "Nila" })  -> placeholders are filled after translating
import { Fragment, createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

// Order here is the order of the language menu. English stays the default.
export const LANGUAGES = {
  ta: { label: "தமிழ்", name: "Tamil", locale: "ta-IN", speech: "ta-IN" },
  en: { label: "English", name: "English", locale: "en-IN", speech: "en-IN" },
  ml: { label: "മലയാളം", name: "Malayalam", locale: "ml-IN", speech: "ml-IN" },
  te: { label: "తెలుగు", name: "Telugu", locale: "te-IN", speech: "te-IN" },
  kn: { label: "ಕನ್ನಡ", name: "Kannada", locale: "kn-IN", speech: "kn-IN" },
  hi: { label: "हिन्दी", name: "Hindi", locale: "hi-IN", speech: "hi-IN" },
};
const KEY = "assura_lang";
const loaders = {
  hi: () => import("../locales/hi.json"),
  ta: () => import("../locales/ta.json"),
  te: () => import("../locales/te.json"),
  ml: () => import("../locales/ml.json"),
  kn: () => import("../locales/kn.json"),
};
const cache = {};          // loaded dictionaries by language code

let current = "en";
export const missing = new Set();   // English strings with no translation in the current language (handy when testing)
if (import.meta.env.DEV) window.__i18nMissing = missing;

const read = () => { try { const v = localStorage.getItem(KEY); return v in LANGUAGES ? v : "en"; } catch { return "en"; } };

async function load(lang) {
  if (lang !== "en" && !cache[lang]) cache[lang] = (await loaders[lang]()).default;
}

/** Load a language's dictionary without switching the portal to it (the voice assistant can answer in another language). */
export const ensureLang = (lang) => load(lang);

const fill = (s, vars) => (vars ? s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] === undefined || vars[k] === null ? m : String(vars[k]))) : s);

/** Translate `key` (English) for `lang`, defaulting to the current language. Outer whitespace is preserved. */
export function t(key, vars, lang = current) {
  if (typeof key !== "string") return key;
  const m = key.match(/^(\s*)([\s\S]*?)(\s*)$/);
  const core = m[2];
  let out = core;
  if (lang !== "en") {
    const hit = cache[lang]?.[core];
    if (hit) out = hit;
    else if (/[A-Za-z]{2,}/.test(core)) missing.add(core);
  }
  return m[1] + fill(out, vars) + m[3];
}

const cap = (x) => x.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
// Backend text that carries numbers or names: matched by pattern, then translated as a template.
const PATTERNS = [
  [/^Admission (\S+) is outside the policy period (\S+) to (\S+)\.$/, "Admission {adm} is outside the policy period {start} to {end}.", (m) => ({ adm: m[1], start: m[2], end: m[3] })],
  [/^Only (\d+) days since inception (\S+); (\d+)-day initial wait applies\.$/, "Only {days} days since the policy started on {date}; a {wait}-day initial waiting period applies.", (m) => ({ days: m[1], date: m[2], wait: m[3] })],
  [/^Declared pre-existing condition '(.+?)' appears linked to the diagnosis \(matched '.+?'\)\. Only (\d+) months since inception; (\d+)-month wait applies\.$/, "Your declared condition \"{name}\" appears linked to this treatment. Only {months} months have passed; a {wait}-month waiting period applies.", (m) => ({ name: m[1], months: m[2], wait: m[3] })],
  [/^(.+?) is under a (\d+)-month waiting period; only (\d+) months since inception (\S+)\.$/, "{name} has a {wait}-month waiting period; only {months} months have passed since {date}.", (m) => ({ name: m[1], wait: m[2], months: m[3], date: m[4] })],
  [/^Diagnosis\/procedure matches the (.+?) exclusion \(term '.+?'\)\.$/, "This treatment falls under the {name} exclusion.", (m) => ({ name: m[1] })],
  [/^(.+?) is not a network hospital; cashless is not available\. Route to reimbursement\.$/, "{name} is not a network hospital, so cashless is not available. Claim by reimbursement.", (m) => ({ name: m[1] })],
  [/^Same policy, hospital and admission date as earlier claim (\d+)$/, "Same policy, hospital and admission date as earlier claim {id}", (m) => ({ id: m[1] })],
  [/^Same patient, hospital and admission date as claim (\d+) under another policy$/, "Same patient, hospital and admission date as claim {id} under another policy", (m) => ({ id: m[1] })],
  [/^The documents sent by the hospital do not agree with each other or with your policy: ([\s\S]+)\.$/, "The documents sent by the hospital do not agree with each other or with your policy: {list}.", (m) => ({ list: m[1].split("; ").map((x) => t(x)).join("; ") })],
  [/^Hospital to upload: (.+)$/, "Hospital to upload: {names}", (m) => ({ names: m[1].split(", ").map((n) => t(cap(n))).join(", ") })],
  [/^Hospital to answer query: ([\s\S]+)$/, "Hospital to answer query: {q}", (m) => ({ q: m[1] })],
  [/^Overdue by (\d+) day\(s\) while: ([\s\S]+)$/, "Overdue by {n} day(s) while: {what}", (m) => ({ n: m[1], what: tx(m[2]) })],
  [/^Overdue by (\d+) hour\(s\) while: ([\s\S]+)$/, "Overdue by {n} hour(s) while: {what}", (m) => ({ n: m[1], what: tx(m[2]) })],
  [/^Pre-authorization approved: cashless limit ([\d,]+) rupees\. Raise the discharge claim after treatment\.$/, "Pre-authorization approved: cashless limit {n} rupees. Raise the discharge claim after treatment.", (m) => ({ n: m[1] })],
  [/^Up to (Rs\. [\d,]+) per day$/, "Up to {amt} per day", (m) => ({ amt: m[1] })],
  [/^Up to (Rs\. [\d,]+) per eye$/, "Up to {amt} per eye", (m) => ({ amt: m[1] })],
  [/^([\d.]+)% of the sum insured, including boarding and nursing\.$/, "{pct}% of the sum insured, including boarding and nursing.", (m) => ({ pct: m[1] })],
  [/^([\d.]+)% of the sum insured\.$/, "{pct}% of the sum insured.", (m) => ({ pct: m[1] })],
  [/^(\d+)% from age (\d+)$/, "{pct}% from age {age}", (m) => ({ pct: m[1], age: m[2] })],
  [/^(\d+) days$/, "{n} days", (m) => ({ n: m[1] })],
  [/^(\d+) months$/, "{n} months", (m) => ({ n: m[1] })],
];
// our internal codes, in case a sentence from the server still carries one (older claims do)
export const CODE_NAMES = {
  POLICY_ACTIVE: "Policy active", INITIAL_WAIT: "Initial waiting period", PED_WAIT: "Pre-existing condition wait", SPECIFIC_WAIT: "Waiting period for this treatment",
  EXCLUSION: "Exclusion", ROOM_RENT: "Room rent", PROPORTIONATE: "Proportionate deduction", SUBLIMIT: "Treatment limit", NETWORK: "Network hospital",
  COPAY: "Co-payment", SI_BALANCE: "Remaining cover", NON_PAYABLE: "Non-payable items", MISSING_DOC: "Missing document", BILLING: "Billing", LOS: "Length of stay",
  MISMATCH: "Mismatch", DUPLICATE: "Duplicate", UNREADABLE: "Unreadable", MEDICAL_NECESSITY: "Medical necessity", FUTURE_DATE: "Future date", UNCLEAR: "Unclear",
};
const CODES = new RegExp(`\\b(?:R\\d\\d_)?(${Object.keys(CODE_NAMES).join("|")})(?: (?:FAIL|REVIEW))?(?=:)`, "g");

/** "14 Oct 2026": the one way dates are written on screen. */
export const niceDate = (d) => (d ? new Date(d.length === 10 ? d + "T00:00:00" : d).toLocaleDateString(LANGUAGES[current].locale, { day: "2-digit", month: "short", year: "numeric" }) : "-");

/** Server text the way people write it: no internal codes, Rs. 1,02,630 and 14 Oct 2026. */
export const pretty = (s) => (typeof s !== "string" ? s : s
  .replace(CODES, (m, k) => t(CODE_NAMES[k]))
  .replace(/Rs\.\s?(\d[\d,]*)/g, (m, n) => `Rs.\u00a0${Number(n.replace(/,/g, "")).toLocaleString("en-IN")}${n.endsWith(",") ? "," : ""}`)
  .replace(/\b\d{4}-(?:0\d|1[0-2])-(?:[0-2]\d|3[01])\b(?!T)/g, (d) => niceDate(d)));

/** Like t(), but also understands the backend's sentences that contain numbers or names. */
export const tx = (text, lang = current) => pretty(translate(text, lang));
function translate(text, lang) {
  if (typeof text !== "string" || !text || lang === "en") return text;
  if (cache[lang]?.[text]) return cache[lang][text];
  for (const [re, key, vars] of PATTERNS) {
    const m = text.match(re);
    if (m) return t(key, vars(m), lang);
  }
  return t(text, undefined, lang);
}
const plainDate = (s) => s.replace(/\b(\d{4})-(\d\d)-(\d\d)\b/g, (d) => new Date(d + "T00:00:00").toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }).replace("Sept", "Sep"));
const isoDate = (s) => s.replace(/\b(\d\d) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{4})\b/g,
  (m, d, mon, y) => `${y}-${String("JanFebMarAprMayJunJulAugSepOctNovDec".indexOf(mon) / 3 + 1).padStart(2, "0")}-${d}`);
// the PATTERNS templates as patterns themselves, so a sentence written by plainFinding is recognised again
const PLAIN = PATTERNS.filter(([, key]) => key.endsWith(".")).map(([, key]) =>
  [new RegExp("^" + key.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{(\w+)\}/g, "(?<$1>.+?)") + "$"), key]);

/** A finding of the rules engine as one plain English sentence: the reviewer's starting point for a note to the patient. */
export function plainFinding(text) {
  for (const [re, key, vars] of PATTERNS) {
    const m = text.match(re);
    if (m) return plainDate(fill(key, vars(m)));
  }
  return plainDate(text);
}

/** The reviewer's note in the reader's language: drafted sentences are translated, the reviewer's own words stay as written. */
export function noteText(note) {
  const whole = (m) => (m && !m.slice(1).some((g) => g.includes(". ")) ? m : null);     // a name never runs over two sentences
  const one = (s) => {
    for (const [re, key] of PLAIN) {
      const m = whole(s.match(re));
      if (m) return t(key, Object.fromEntries(Object.entries(m.groups).map(([k, v]) => [k, isoDate(v)])));
    }
    for (const [re, key, vars] of PATTERNS) {
      const m = whole(s.match(re));
      if (m) return t(key, vars(m));
    }
    return s;
  };
  const line = (s) => { const said = one(s); return said !== s ? said : s.replace(/\. (?=[A-Z])/g, ".\u0000").split("\u0000").map(one).join(" "); };
  return pretty(note.split("\n").map(line).join("\n"));
}
export const tFor = (lang) => (key, vars) => t(key, vars, lang);
export const locale = () => LANGUAGES[current].locale;
export const currentLang = () => current;

const Ctx = createContext({ lang: "en", setLang: () => {} });
export const useLang = () => useContext(Ctx);

/** Wraps the router's routes. Changing the language re-mounts the screens so every t() call runs again. */
export function LangProvider({ children }) {
  const [lang, setLangState] = useState("en");
  const [ready, setReady] = useState(false);

  const apply = useCallback(async (next) => {
    await load(next);
    current = next;
    missing.clear();
    document.documentElement.lang = next;
    setLangState(next);
  }, []);

  useEffect(() => { apply(read()).finally(() => setReady(true)); }, [apply]);

  const setLang = useCallback((next) => {
    if (!(next in LANGUAGES)) return;
    try { localStorage.setItem(KEY, next); } catch { /* storage unavailable */ }
    return apply(next);
  }, [apply]);

  const value = useMemo(() => ({ lang, setLang }), [lang, setLang]);
  if (!ready) return null;
  return <Ctx.Provider value={value}><Fragment key={lang}>{children}</Fragment></Ctx.Provider>;
}
