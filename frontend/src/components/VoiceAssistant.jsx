import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, Mic, Send, Square, Volume2 } from "lucide-react";
import { cn } from "../lib/utils";
import { LANGUAGES, ensureLang, t, tFor, useLang } from "../lib/i18n";
import { answer } from "../lib/voiceStatus";
import { api } from "../lib/api";
import { Button, Card, CardBody, Input } from "./ui/ui";

const Recognition = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
const canRecord = typeof window !== "undefined" && typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices?.getUserMedia;   // Whisper path: works in every modern browser
const canSpeak = typeof window !== "undefined" && "speechSynthesis" in window;

const MAX_RECORD_MS = 30000;
const SUGGEST = ["What's my claim status?", "How much cover is left?", "Tell me about all my claims"];
const ERR = {
  "not-allowed": "Microphone access is blocked. Allow it in the browser's address bar, or type your question instead.",
  "service-not-allowed": "Microphone access is blocked. Allow it in the browser's address bar, or type your question instead.",
  "no-speech": "I did not hear anything. Tap the microphone and try again.",
  "audio-capture": "No microphone was found. You can type your question instead.",
  network: "Speech recognition needs an internet connection. You can type your question instead.",
};

// true when the device lists its voices and none of them speaks this language (an empty list means "not known yet")
function noVoiceFor(lang) {
  if (!canSpeak || lang === "en") return false;
  const voices = window.speechSynthesis.getVoices();
  return voices.length > 0 && !voices.some((v) => v.lang.toLowerCase().startsWith(lang));
}

function speak(text, lang, onEnd) {
  if (!canSpeak) return onEnd?.();
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = LANGUAGES[lang].speech;
  const voice = window.speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith(lang));
  if (voice) u.voice = voice;
  u.onend = u.onerror = () => onEnd?.();
  window.speechSynthesis.speak(u);
}

/** Ask about your claims by voice (or by typing). Answers come only from the signed-in patient's own data. */
export default function VoiceAssistant({ claims, policies }) {
  const { lang: portal } = useLang();
  const [lang, setLang] = useState(portal);      // the language you speak and are answered in: starts as the portal language, can be changed here
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [typed, setTyped] = useState("");
  const [turn, setTurn] = useState(null);       // { q, a, lang, ai }
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");          // "" | "transcribing" | "thinking"
  const rec = useRef(null);                      // browser speech recognition (fallback)
  const mic = useRef(null);                      // { recorder, stream, timer, discard } while recording for Whisper
  const latest = useRef(0);                      // ignore an answer that arrives after a newer question

  const releaseMic = () => {
    const m = mic.current;
    if (!m) return;
    clearTimeout(m.timer);
    m.stream.getTracks().forEach((x) => x.stop());
    mic.current = null;
  };
  const stopAll = useCallback(() => {
    latest.current += 1;
    rec.current?.abort?.();
    if (mic.current) { mic.current.discard = true; try { mic.current.recorder.stop(); } catch { /* already stopped */ } releaseMic(); }
    if (canSpeak) window.speechSynthesis.cancel();
    setListening(false);
    setSpeaking(false);
    setBusy("");
  }, []);
  useEffect(() => stopAll, [stopAll]);
  useEffect(() => { if (canSpeak) window.speechSynthesis.getVoices(); }, []);   // some browsers load voices lazily

  const ask = async (q) => {
    const text = q.trim();
    if (!text) return;
    const mine = ++latest.current;
    setNote("");
    setBusy("thinking");
    let a, ai = false;
    try { a = (await api.patientAsk(text, lang)).answer; ai = true; }              // Groq phrases it from the patient's own data
    catch { a = answer(text, { claims, policies }, lang); }                          // AI unavailable: the built-in answers still work
    if (mine !== latest.current) return;
    setBusy("");
    setTurn({ q: text, a, lang, ai });
    setSpeaking(canSpeak);
    speak(a, lang, () => setSpeaking(false));
  };

  const pick = async (code) => {      // the built-in answers need that language's dictionary, which is only loaded for the portal language
    stopAll();
    await ensureLang(code);
    setLang(code);
    setTurn(null);
    setNote("");
  };

  const micError = (e) => setNote(t(ERR[e?.name === "NotFoundError" ? "audio-capture" : "not-allowed"]));

  const record = async () => {                  // record a short clip and let Whisper transcribe it
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (e) { return micError(e); }
    const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported?.(m)) || "";
    const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    const chunks = [];
    const m = { recorder, stream, discard: false, timer: setTimeout(() => recorder.state === "recording" && recorder.stop(), MAX_RECORD_MS) };
    mic.current = m;
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    recorder.onstop = async () => {
      const discard = m.discard;
      if (mic.current === m) releaseMic();
      setListening(false);
      if (discard) return;
      const type = recorder.mimeType || mime || "audio/webm";
      const blob = new Blob(chunks, { type });
      if (blob.size < 1500) return setNote(t(ERR["no-speech"]));
      const mine = ++latest.current;
      setBusy("transcribing");
      try {
        const { text } = await api.patientTranscribe(blob, lang, `speech.${type.includes("mp4") ? "mp4" : "webm"}`);
        if (mine !== latest.current) return;
        setBusy("");
        if (!/[\p{L}\p{N}]/u.test(text)) return setNote(t(ERR["no-speech"]));
        ask(text);
      } catch {
        if (mine !== latest.current) return;
        setBusy("");
        setNote(t("I could not understand the recording. Please try again or type your question."));
      }
    };
    recorder.start();
    setListening(true);
  };

  const listen = () => {
    if (listening) {                                     // second tap: stop recording and send it
      if (mic.current) { mic.current.recorder.stop(); return; }
      return stopAll();
    }
    stopAll();
    setNote("");
    if (canRecord) return record();
    const r = new Recognition();                         // old fallback: the browser's own speech recognition
    r.lang = LANGUAGES[lang].speech;
    r.interimResults = false;
    r.maxAlternatives = 1;
    r.onresult = (e) => ask(e.results[0][0].transcript);
    r.onerror = (e) => { if (e.error !== "aborted") setNote(t(ERR[e.error] || "I could not hear that. Please try again or type your question.")); };
    r.onend = () => setListening(false);
    rec.current = r;
    try { r.start(); setListening(true); } catch { setNote(t("The microphone is already in use. Please try again.")); }
  };

  return (
    <Card>
      <CardBody className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-600">{t("Ask about your claim")}</h2>
            <p className="mt-1 text-sm text-slate-600">{t("Say or type a question, like \"What is my claim status?\" Replies use only your own claims.")}</p>
          </div>
        </div>

        <div role="radiogroup" aria-label={t("Voice language")} className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-medium text-slate-600">{t("Voice language")}</span>
          {Object.entries(LANGUAGES).map(([code, l]) => (
            <button key={code} type="button" role="radio" aria-checked={code === lang} onClick={() => pick(code)}
              className={cn("min-h-9 rounded-full px-3 text-sm font-medium ring-1 ring-inset transition",
                code === lang ? "bg-sky-600 text-white ring-sky-600" : "bg-slate-50 text-slate-700 ring-slate-300 hover:bg-slate-100")}>{l.label}</button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(canRecord || Recognition) && (
            <Button type="button" size="lg" variant={listening ? "danger" : "default"} onClick={listen} aria-pressed={listening} disabled={!!busy}>
              {listening ? <Square size={16} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />}
              {listening ? t("Listening… tap to stop") : t("Tap and speak")}
            </Button>
          )}
          <form className="flex w-full min-w-0 gap-2 sm:w-auto sm:flex-1" onSubmit={(e) => { e.preventDefault(); ask(typed); setTyped(""); }}>
            <label className="sr-only" htmlFor="voice-q">{t("Type your question")}</label>
            <Input id="voice-q" value={typed} onChange={(e) => setTyped(e.target.value)} className="min-w-0 flex-1"
              placeholder={t("Or type your question…")} />
            <Button type="submit" variant="outline" disabled={!typed.trim()} aria-label={t("Ask")}><Send size={16} aria-hidden="true" /></Button>
          </form>
        </div>
        {!canRecord && !Recognition && <p className="text-xs text-slate-600">{t("Voice input is not supported in this browser. Use Chrome or Edge for the microphone, or type your question.")}</p>}

        <div className="flex flex-wrap gap-2" aria-label={t("Suggested questions")}>
          {SUGGEST.map((sq) => tFor(lang)(sq)).map((s) => (
            <button key={s} type="button" onClick={() => ask(s)}
              className="min-h-9 rounded-full bg-slate-50 px-3 text-xs font-medium text-slate-700 ring-1 ring-inset ring-slate-300 hover:bg-slate-100">{s}</button>
          ))}
        </div>

        <div role="status" aria-live="polite" className="min-h-[1px]">
          {busy && <p className="flex items-center gap-2 rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700"><Loader2 size={15} className="animate-spin" aria-hidden="true" />{busy === "transcribing" ? t("Listening to your recording…") : t("Finding your answer…")}</p>}
          {note && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{note}</p>}
          {turn && (
            <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50/70 p-4">
              <p className="text-xs text-slate-600">{t("You asked:")} <span className="font-medium text-slate-800">“{turn.q}”</span></p>
              <p className="flex gap-2 text-base leading-relaxed text-slate-900">
                <Volume2 size={18} className={cn("mt-1 shrink-0", speaking ? "text-teal-600" : "text-slate-400")} aria-hidden="true" />
                <span lang={turn.lang}>{turn.a}</span>
              </p>
              {noVoiceFor(turn.lang) && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{t("This device has no {language} voice, so the reply may not be read aloud. You can still read it here.", { language: LANGUAGES[turn.lang].label })}</p>}
              {turn.ai && <p className="pl-7 text-xs text-slate-500">{t("Answered by AI using only your own claim data. A reviewer makes the final decision.")}</p>}
              {canSpeak && (
                <div className="flex gap-2 pl-7">
                  {speaking
                    ? <Button type="button" size="sm" variant="outline" onClick={stopAll}><Square size={12} aria-hidden="true" /> {t("Stop")}</Button>
                    : <Button type="button" size="sm" variant="outline" onClick={() => { setSpeaking(true); speak(turn.a, turn.lang, () => setSpeaking(false)); }}><Volume2 size={12} aria-hidden="true" /> {t("Play again")}</Button>}
                </div>
              )}
            </div>
          )}
        </div>
      </CardBody>
    </Card>
  );
}
