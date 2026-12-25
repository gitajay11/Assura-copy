// Turns a spoken (or typed) question into a short, speakable answer about the patient's own claims.
// Pure functions, no network: every sentence is built from facts the rules engine already decided, nothing is invented.
// Replies are spoken in the portal language (English or one of the regional languages).
import { headline } from "../pages/PatientView";
import { tFor, tx } from "./i18n";

const DIGIT_SETS = ["०१२३४५६७८९", "௦௧௨௩௪௫௬௭௮௯", "౦౧౨౩౪౫౬౭౮౯", "൦൧൨൩൪൫൬൭൮൯", "೦೧೨೩೪೫೬೭೮೯"];
const digits = (s) => DIGIT_SETS.reduce((acc, set) => acc.replace(new RegExp(`[${set}]`, "g"), (d) => set.indexOf(d)), s);

const RUPEE = { hi: "रुपये", ta: "ரூபாய்", te: "రూపాయలు", ml: "രൂപ", kn: "ರೂಪಾಯಿ" };
const rs = (n, lang) => {
  const v = Math.round(n).toLocaleString("en-IN");
  return RUPEE[lang] ? `${v} ${RUPEE[lang]}` : `Rs. ${v}`;
};
const full = (lang) => (lang === "en" ? "." : lang === "hi" ? "।" : ".");

// What each language calls the things a patient asks about (matched against the lower-cased question).
const COVER = /cover|remaining|balance|\bleft\b|कवर|बाकी|बचा|शेष|காப்பீடு|கவர்|மீதம்|பாக்கி|కవర్|మిగిలి|బ్యాలెన్స్|కవరేజ్|കവർ|ബാക്കി|ശേഷി|ബാലൻസ്|ಕವರ್|ಉಳಿ|ಬಾಕಿ|ಬ್ಯಾಲೆನ್ಸ್/;
const ALL = /\ball\b|every|how many|सभी|सारे|कितने|அனைத்து|எல்லா|எத்தனை|అన్ని|ఎన్ని|എല്ലാ|എത്ര|ಎಲ್ಲಾ|ಎಷ್ಟು/;
// plan rules (waiting periods, exclusions) need the AI; without it, point to the policy page instead of guessing
const TERMS = /waiting period|not cover|exclu|प्रतीक्षा|कवर नहीं|காத்திருப்பு|உள்ளடக்காது|వేచి|కవర్ చేయ|കാത്തിരിപ്പ്|ഉൾപ്പെടാത്ത|ಕಾಯುವ|ಒಳಗೊಳ್ಳ/;
const CLAIM_NUMBER = /(?:claim|क्लेम|கிளெய்ம்|క్లెయిమ్|ക്ലെയിം|ಕ್ಲೈಮ್|number|नंबर|எண்|నంబర్|നമ്പർ|ಸಂಖ್ಯೆ|#)\s*(?:no\.?|number)?\s*#?\s*(\d+)/;

const OWNER = { Hospital: "the hospital", "TPA-AI": "our system", Reviewer: "the insurance reviewer", Insurer: "the insurer", Patient: "you" };
const DONE = new Set(["SETTLEMENT", "REJECTED"]);

export function describeClaim(c, lang = "en") {
  const t = tFor(lang);
  const pre = c.claim_type === "preauth";
  const stop = full(lang);
  const parts = [t(pre ? "Pre-authorization {id}." : "Claim {id}.", { id: c.id })];
  parts.push(`${headline(c.state, c.claim_type, lang, c.appeal?.status).replace(/[.।]$/, "")}${stop}`);
  const owner = OWNER[c.owner];
  if (owner && !DONE.has(c.state) && c.state !== "APPROVED") parts.push(t("It is with {owner} right now.", { owner: t(owner) }));
  if (c.pending_action && !DONE.has(c.state) && c.state !== "APPROVED") parts.push(`${tx(c.pending_action, lang).replace(/[.।]$/, "")}${stop}`);
  if (c.payable != null) {
    if (pre) parts.push(t("The cashless limit is {amt}.", { amt: rs(c.payable, lang) }));
    else parts.push(t("The insurer pays {paid} and you pay {owe}.", { paid: rs(c.payable, lang), owe: rs(c.patient_owes, lang) }));
  } else if (c.estimate) {
    parts.push(t("Estimate: the insurer may pay about {amt}.", { amt: rs(c.estimate.payable, lang) }));
  }
  if (c.state === "REJECTED" && c.rejection_headline) parts.push(t("Reason: {reason}.", { reason: tx(c.rejection_headline, lang) }));
  return parts.join(" ");
}

function describeCover(policies, lang) {
  const t = tFor(lang);
  if (!policies?.length) return t("I could not find any policies for you.");
  return policies.map((p) => t("On your {plan} policy with {provider}, {left} of cover is left out of {total}.",
    { plan: p.plan, provider: p.provider_short, left: rs(p.remaining, lang), total: rs(p.sum_insured, lang) })).join(" ");
}

/** Works out what was asked and answers from the patient's own claims (newest first) and policies. */
export function answer(question, { claims = [], policies = [] }, lang = "en") {
  const t = tFor(lang);
  const q = digits(String(question || "")).toLowerCase();
  if (TERMS.test(q)) return t("I can't answer that right now. Open the policy in your profile to see what it covers.");
  if (COVER.test(q)) return describeCover(policies, lang);
  if (!claims.length) return t("There are no claims on your policies yet.");

  const num = q.match(CLAIM_NUMBER) || q.match(/\b(\d{1,6})\b/);
  if (num) {
    const hit = claims.find((c) => String(c.id) === num[1]);
    return hit ? describeClaim(hit, lang) : t("I could not find claim {n} on your policies.", { n: num[1] });
  }
  if (ALL.test(q) && claims.length > 1) {
    const active = claims.filter((c) => c.bucket === "active").length;
    return [t("You have {n} claims, {active} of them active.", { n: claims.length, active }), ...claims.slice(0, 3).map((c) => describeClaim(c, lang))].join(" ");
  }
  const latest = claims.find((c) => c.bucket === "active") || claims[0];
  const out = describeClaim(latest, lang);
  return claims.length > 1 ? `${out} ${t("You have {n} claims in total. Say a claim number to hear another.", { n: claims.length })}` : out;
}
