import { useCallback, useEffect, useRef, useState } from "react";
import { Mic, Send, Square, Volume2 } from "lucide-react";
import { cn } from "../lib/utils";
import { LANGS, answer } from "../lib/voiceStatus";
import { Button, Card, CardBody, Input } from "./ui/ui";

const Recognition = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
const canSpeak = typeof window !== "undefined" && "speechSynthesis" in window;

const SUGGEST = {
  en: ["What's my claim status?", "How much cover is left?", "Tell me about all my claims"],
  hi: ["मेरे क्लेम का स्टेटस क्या है?", "मेरा कितना कवर बाकी है?", "मेरे सभी क्लेम बताओ"],
};
const ERR = {
  "not-allowed": "Microphone access is blocked. Allow it in the browser's address bar, or type your question instead.",
  "service-not-allowed": "Microphone access is blocked. Allow it in the browser's address bar, or type your question instead.",
  "no-speech": "I did not hear anything. Tap the microphone and try again.",
  "audio-capture": "No microphone was found. You can type your question instead.",
  network: "Speech recognition needs an internet connection. You can type your question instead.",
};

function speak(text, lang, onEnd) {
  if (!canSpeak) return onEnd?.();
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = LANGS[lang].speech;
  const voice = window.speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith(lang));
  if (voice) u.voice = voice;
  u.onend = u.onerror = () => onEnd?.();
  window.speechSynthesis.speak(u);
}

/** Ask about your claims by voice (or by typing). Answers come only from the signed-in patient's own data. */
export default function VoiceAssistant({ claims, policies }) {
  const [lang, setLang] = useState(() => {
    try { return localStorage.getItem("assura_voice_lang") === "hi" ? "hi" : "en"; } catch { return "en"; }
  });
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [typed, setTyped] = useState("");
  const [turn, setTurn] = useState(null);       // { q, a }
  const [note, setNote] = useState("");
  const rec = useRef(null);

  const stopAll = useCallback(() => {
    rec.current?.abort?.();
    if (canSpeak) window.speechSynthesis.cancel();
    setListening(false);
    setSpeaking(false);
  }, []);
  useEffect(() => stopAll, [stopAll]);
  useEffect(() => { try { localStorage.setItem("assura_voice_lang", lang); } catch { /* storage unavailable */ } }, [lang]);
  useEffect(() => { if (canSpeak) window.speechSynthesis.getVoices(); }, []);   // some browsers load voices lazily

  const ask = (q) => {
    const text = q.trim();
    if (!text) return;
    const a = answer(text, { claims, policies }, lang);
    setNote("");
    setTurn({ q: text, a });
    setSpeaking(canSpeak);
    speak(a, lang, () => setSpeaking(false));
  };

  const listen = () => {
    if (listening) return stopAll();
    stopAll();
    const r = new Recognition();
    r.lang = LANGS[lang].speech;
    r.interimResults = false;
    r.maxAlternatives = 1;
    r.onresult = (e) => ask(e.results[0][0].transcript);
    r.onerror = (e) => { if (e.error !== "aborted") setNote(ERR[e.error] || "I could not hear that. Please try again or type your question."); };
    r.onend = () => setListening(false);
    rec.current = r;
    setNote("");
    try { r.start(); setListening(true); } catch { setNote("The microphone is already in use. Please try again."); }
  };

  return (
    <Card>
      <CardBody className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-600">Ask about your claim</h2>
            <p className="mt-1 text-sm text-slate-600">Say or type a question, like "What is my claim status?" Replies use only your own claims.</p>
          </div>
          <div className="inline-flex rounded-lg bg-slate-100 p-1" role="group" aria-label="Language">
            {Object.entries(LANGS).map(([k, l]) => (
              <button key={k} type="button" aria-pressed={lang === k} onClick={() => { stopAll(); setLang(k); }}
                className={cn("min-h-9 rounded-md px-3 text-sm font-medium transition", lang === k ? "bg-white text-teal-700 shadow-sm" : "text-slate-600 hover:text-slate-900")}>
                {l.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {Recognition && (
            <Button type="button" size="lg" variant={listening ? "danger" : "default"} onClick={listen} aria-pressed={listening}>
              {listening ? <Square size={16} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />}
              {listening ? "Listening… tap to stop" : lang === "hi" ? "बोलकर पूछें" : "Tap and speak"}
            </Button>
          )}
          <form className="flex w-full min-w-0 gap-2 sm:w-auto sm:flex-1" onSubmit={(e) => { e.preventDefault(); ask(typed); setTyped(""); }}>
            <label className="sr-only" htmlFor="voice-q">Type your question</label>
            <Input id="voice-q" value={typed} onChange={(e) => setTyped(e.target.value)} className="min-w-0 flex-1"
              placeholder={lang === "hi" ? "या यहाँ लिखें…" : "Or type your question…"} />
            <Button type="submit" variant="outline" disabled={!typed.trim()} aria-label="Ask"><Send size={16} aria-hidden="true" /></Button>
          </form>
        </div>
        {!Recognition && <p className="text-xs text-slate-600">Voice input is not supported in this browser. Use Chrome or Edge for the microphone, or type your question.</p>}

        <div className="flex flex-wrap gap-2" aria-label="Suggested questions">
          {SUGGEST[lang].map((s) => (
            <button key={s} type="button" onClick={() => ask(s)}
              className="min-h-9 rounded-full bg-slate-50 px-3 text-xs font-medium text-slate-700 ring-1 ring-inset ring-slate-300 hover:bg-slate-100">{s}</button>
          ))}
        </div>

        <div role="status" aria-live="polite" className="min-h-[1px]">
          {note && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{note}</p>}
          {turn && (
            <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50/70 p-4">
              <p className="text-xs text-slate-600">You asked: <span className="font-medium text-slate-800">“{turn.q}”</span></p>
              <p className="flex gap-2 text-base leading-relaxed text-slate-900">
                <Volume2 size={18} className={cn("mt-1 shrink-0", speaking ? "text-teal-600" : "text-slate-400")} aria-hidden="true" />
                <span lang={lang}>{turn.a}</span>
              </p>
              {canSpeak && (
                <div className="flex gap-2 pl-7">
                  {speaking
                    ? <Button type="button" size="sm" variant="outline" onClick={stopAll}><Square size={12} aria-hidden="true" /> Stop</Button>
                    : <Button type="button" size="sm" variant="outline" onClick={() => { setSpeaking(true); speak(turn.a, lang, () => setSpeaking(false)); }}><Volume2 size={12} aria-hidden="true" /> Play again</Button>}
                </div>
              )}
            </div>
          )}
        </div>
      </CardBody>
    </Card>
  );
}
