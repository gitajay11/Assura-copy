// Turns a spoken (or typed) question into a short, speakable answer about the patient's own claims.
// Pure functions, no network: every sentence is built from facts the rules engine already decided, nothing is invented.
import { headline } from "../pages/PatientView";

export const LANGS = {
  en: { label: "English", speech: "en-IN" },
  hi: { label: "हिंदी", speech: "hi-IN" },
};

const DEVANAGARI = "०१२३४५६७८९";
const digits = (s) => s.replace(/[०-९]/g, (d) => DEVANAGARI.indexOf(d));
const rs = (n, lang) => (lang === "hi" ? `${Math.round(n).toLocaleString("en-IN")} रुपये` : `Rs. ${Math.round(n).toLocaleString("en-IN")}`);

const HI_STATE = {
  SUBMITTED: "आपका क्लेम हमें मिल गया है",
  DOCS_CHECK: "हम आपके दस्तावेज़ों की जाँच कर रहे हैं",
  INCOMPLETE: "कुछ दस्तावेज़ अस्पताल से चाहिए",
  AWAITING_HOSPITAL: "हम अस्पताल के जवाब का इंतज़ार कर रहे हैं",
  AI_REVIEW: "आपके क्लेम की समीक्षा हो रही है",
  REVIEWER_QUEUE: "अब बीमा समीक्षक आपका क्लेम देखेंगे",
  QUERY_RAISED: "हमने अस्पताल से एक सवाल पूछा है",
  APPROVED: "आपका क्लेम मंज़ूर हो गया है",
  SETTLEMENT: "आपके क्लेम का भुगतान हो गया है",
  REJECTED: "आपका क्लेम मंज़ूर नहीं हो सका",
};
const HI_PRE = {
  APPROVED: "आपका प्री-ऑथराइज़ेशन मंज़ूर हो गया है",
  SETTLEMENT: "आपका प्री-ऑथराइज़ेशन मंज़ूर हो गया है",
  REJECTED: "आपका प्री-ऑथराइज़ेशन मंज़ूर नहीं हो सका",
};
const OWNER = {
  en: { Hospital: "the hospital", "TPA-AI": "our system", Reviewer: "the insurance reviewer", Insurer: "the insurer", Patient: "you" },
  hi: { Hospital: "अस्पताल", "TPA-AI": "हमारी प्रणाली", Reviewer: "बीमा समीक्षक", Insurer: "बीमा कंपनी", Patient: "आप" },
};
const DONE = new Set(["SETTLEMENT", "REJECTED"]);

export function describeClaim(c, lang = "en") {
  const pre = c.claim_type === "preauth";
  const hi = lang === "hi";
  const kind = hi ? (pre ? "प्री-ऑथराइज़ेशन" : "क्लेम") : pre ? "Pre-authorization" : "Claim";
  const stop = hi ? "।" : ".";
  const parts = [`${kind} ${c.id}${stop}`];
  parts.push(hi ? `${(pre && HI_PRE[c.state]) || HI_STATE[c.state]}${stop}` : `${headline(c.state, c.claim_type)}${stop}`);
  const owner = (OWNER[lang] || OWNER.en)[c.owner];
  if (owner && !DONE.has(c.state) && c.state !== "APPROVED") {
    parts.push(hi ? `अभी यह ${owner} के पास है।` : `It is with ${owner} right now.`);
  }
  if (!hi && c.pending_action && !DONE.has(c.state) && c.state !== "APPROVED") parts.push(`${c.pending_action.replace(/\.$/, "")}.`);
  if (c.payable != null) {
    if (pre) parts.push(hi ? `कैशलेस सीमा ${rs(c.payable, lang)} है।` : `The cashless limit is ${rs(c.payable, lang)}.`);
    else parts.push(hi ? `बीमा कंपनी ${rs(c.payable, lang)} देगी और आपको ${rs(c.patient_owes, lang)} देना होगा।` : `The insurer pays ${rs(c.payable, lang)} and you pay ${rs(c.patient_owes, lang)}.`);
  } else if (c.estimate) {
    parts.push(hi ? `अनुमान: बीमा कंपनी करीब ${rs(c.estimate.payable, lang)} दे सकती है।` : `Estimate: the insurer may pay about ${rs(c.estimate.payable, lang)}.`);
  }
  if (!hi && c.state === "REJECTED" && c.rejection_headline) parts.push(`Reason: ${c.rejection_headline}.`);
  return parts.join(" ");
}

function describeCover(policies, lang) {
  if (!policies?.length) return lang === "hi" ? "आपकी कोई पॉलिसी नहीं मिली।" : "I could not find any policies for you.";
  return policies.map((p) => (lang === "hi"
    ? `${p.provider_short} की ${p.plan} पॉलिसी में ${rs(p.remaining, lang)} का कवर बाकी है, कुल ${rs(p.sum_insured, lang)} में से।`
    : `On your ${p.plan} policy with ${p.provider_short}, ${rs(p.remaining, lang)} of cover is left out of ${rs(p.sum_insured, lang)}.`)).join(" ");
}

/** Works out what was asked and answers from the patient's own claims (newest first) and policies. */
export function answer(question, { claims = [], policies = [] }, lang = "en") {
  const hi = lang === "hi";
  const q = digits(String(question || "")).toLowerCase();
  if (/cover|remaining|balance|\bleft\b|कवर|बाकी|बचा|शेष/.test(q)) return describeCover(policies, lang);
  if (!claims.length) return hi ? "आपकी पॉलिसी पर अभी कोई क्लेम नहीं है।" : "There are no claims on your policies yet.";

  const num = q.match(/(?:claim|क्लेम|number|नंबर|#)\s*(?:no\.?|number)?\s*#?\s*(\d+)/) || q.match(/\b(\d{1,6})\b/);
  if (num) {
    const hit = claims.find((c) => String(c.id) === num[1]);
    return hit ? describeClaim(hit, lang)
      : hi ? `मुझे आपके क्लेम में नंबर ${num[1]} नहीं मिला।` : `I could not find claim ${num[1]} on your policies.`;
  }
  if (/\ball\b|every|how many|सभी|सारे|कितने/.test(q) && claims.length > 1) {
    const active = claims.filter((c) => c.bucket === "active").length;
    const head = hi ? `आपके ${claims.length} क्लेम हैं, जिनमें ${active} चालू हैं।` : `You have ${claims.length} claims, ${active} of them active.`;
    return [head, ...claims.slice(0, 3).map((c) => describeClaim(c, lang))].join(" ");
  }
  const latest = claims.find((c) => c.bucket === "active") || claims[0];
  const out = describeClaim(latest, lang);
  return claims.length > 1
    ? `${out} ${hi ? `आपके कुल ${claims.length} क्लेम हैं। किसी और के बारे में पूछने के लिए क्लेम का नंबर बोलें।` : `You have ${claims.length} claims in total. Say a claim number to hear another.`}`
    : out;
}
