import { useCallback, useEffect, useRef, useState } from "react";

type Listener = {
  processLocally?: boolean;
  lang: string;
  onresult: (event: {
    results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>;
  }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  start: () => void;
  abort: () => void;
};
type Engine = new () => Listener;
const unavailable = "On-device voice is unavailable. Type your message instead.";

const denied = "Microphone access denied. You can still type.";
function voiceError(code: string) {
  switch (code) {
    case "NotAllowedError":
    case "not-allowed":
    case "service-not-allowed":
      return denied;
    case "language-not-supported":
      return "No local language pack. Choose another speech language or type.";
    case "audio-capture":
    case "NotFoundError":
      return "Microphone unavailable. Check your input device or type.";
    case "no-speech":
      return "No speech detected. Try again or type.";
    default:
      return unavailable;
  }
}

export function Voice({
  disabled,
  review,
  onDraft,
  language,
  onLanguage,
}: {
  language: string;
  onLanguage: (language: string) => void;
  disabled: boolean;
  review: string;
  onDraft: (s: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const current = useRef<Listener | null>(null);
  const playback = useRef<SpeechSynthesisUtterance | null>(null);
  const timer = useRef<number | undefined>(undefined);

  const cancelInput = useCallback(() => {
    const listener = current.current;
    current.current = null;
    clearTimeout(timer.current);
    try {
      listener?.abort();
    } catch {
      setNotice("Check your microphone controls before retrying.");
    }
    setListening(false);
  }, []);
  const mute = useCallback(() => {
    if (playback.current) {
      playback.current = null;
      try {
        window.speechSynthesis?.cancel();
      } catch {
        setNotice("Check your audio controls before retrying.");
      }
      setSpeaking(false);
    }
  }, []);
  // Discard late callbacks when the conversation or displayed review changes.
  useEffect(() => {
    if (disabled) cancelInput();
    if (!review) mute();
    function stopOnHide() {
      if (document.hidden) {
        cancelInput();
        mute();
      }
    }
    document.addEventListener("visibilitychange", stopOnHide);
    return () => {
      document.removeEventListener("visibilitychange", stopOnHide);
      cancelInput();
      mute();
    };
  }, [disabled, review, cancelInput, mute]);

  function listen() {
    mute();
    setNotice("");
    const w = window as Window & { SpeechRecognition?: Engine; webkitSpeechRecognition?: Engine };
    const Engine = w.SpeechRecognition ?? w.webkitSpeechRecognition;
    if (!Engine) return setNotice(unavailable);
    try {
      const r = new Engine();
      if (!("processLocally" in r)) return setNotice(unavailable);
      r.processLocally = true;
      if (!r.processLocally) return setNotice(unavailable);
      r.lang = language;
      current.current = r;
      // Results are cumulative. A later segment can qualify an earlier "yes".
      let transcript = "";
      r.onresult = (e) => {
        if (current.current !== r) return;
        const results = Array.from(e.results);
        transcript = results.every((part) => part.isFinal && part[0]?.transcript?.trim())
          ? results.map((part) => part[0].transcript.trim()).join(" ")
          : "";
      };
      r.onerror = (e) => {
        if (current.current !== r) return;
        cancelInput();
        setNotice(voiceError(e.error));
      };
      r.onend = () => {
        if (current.current !== r) return;
        current.current = null;
        clearTimeout(timer.current);
        setListening(false);
        if (!transcript) return setNotice("No complete speech detected. Try again or type.");
        if (transcript.length > 500) return setNotice("Try a shorter message or type instead.");
        onDraft(transcript);
        setNotice("Check the draft before sending.");
      };
      setListening(true);
      timer.current = window.setTimeout(() => {
        cancelInput();
        setNotice("Listening timed out. Try again or type.");
      }, 10000);
      r.start();
    } catch (e) {
      cancelInput();
      setNotice(voiceError(e instanceof Error ? e.name : ""));
    }
  }
  function speak() {
    cancelInput();
    setNotice("");
    try {
      const synth = window.speechSynthesis;
      const voices =
        synth?.getVoices().filter((v) => v.localService && /^en(?:[-_]|$)/i.test(v.lang)) ?? [];
      const voice =
        voices.find((v) => v.lang === language) ??
        voices.find((v) => v.lang === "en-IN") ??
        voices[0];
      if (!voice || typeof SpeechSynthesisUtterance === "undefined")
        return setNotice("No local English voice. Read the review above.");
      const utterance = new SpeechSynthesisUtterance(review);
      utterance.voice = voice;
      utterance.lang = voice.lang;
      playback.current = utterance;
      utterance.onend = () => {
        if (playback.current === utterance) mute();
      };
      utterance.onerror = () => {
        if (playback.current === utterance) {
          mute();
          setNotice("Playback failed. Read the review above.");
        }
      };
      setSpeaking(true);
      synth.speak(utterance);
    } catch {
      mute();
      setNotice("Playback unavailable.");
    }
  }
  return (
    <div className="voice choices">
      <button
        type="button"
        className="link"
        aria-expanded={open}
        onClick={() => {
          cancelInput();
          mute();
          setNotice("");
          setOpen(!open);
        }}
      >
        Voice input
      </button>
      {open && (
        <>
          <select
            aria-label="Speech language"
            value={language}
            disabled={listening || speaking}
            onChange={(e) => {
              onLanguage(e.target.value);
              setNotice("");
            }}
          >
            <option value="en-IN">English (India)</option>
            <option value="hi-IN">हिन्दी (भारत)</option>
            <option value="en-US">English (US)</option>
            <option value="en-GB">English (UK)</option>
          </select>
          <button
            className="chip"
            type="button"
            disabled={disabled}
            onClick={listening ? cancelInput : listen}
          >
            {listening ? "Stop listening" : "Start listening"}
          </button>
          {review && (
            <button type="button" className="link" onClick={speaking ? mute : speak}>
              {speaking ? "Mute" : "Read preview"}
            </button>
          )}
          <small aria-live="polite">
            {listening
              ? "Listening on device…"
              : notice || "On device only · 10 seconds · Edit before sending"}
          </small>
        </>
      )}
    </div>
  );
}
