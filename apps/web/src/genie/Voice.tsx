import { useCallback, useEffect, useRef, useState } from "react";
import { toHinglish } from "./hinglish.ts";
import { SignalOrb } from "./SignalOrb.tsx";

type Listener = {
  processLocally?: boolean;
  lang: string;
  continuous?: boolean;
  interimResults?: boolean;
  maxAlternatives?: number;
  onresult: (event: {
    resultIndex?: number;
    results: ArrayLike<{ isFinal: boolean; 0?: { transcript?: string } }>;
  }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  start: () => void;
  stop?: () => void;
  abort: () => void;
};
type LocalStatus = "checking" | "available" | "downloadable" | "downloading" | "unavailable";
type AvailabilityOptions = { langs: string[]; processLocally: boolean };
type Engine = {
  new (): Listener;
  available?: (options: AvailabilityOptions) => Promise<string>;
  install?: (options: AvailabilityOptions) => Promise<boolean>;
};

function toLocalStatus(value: string): LocalStatus {
  if (value === "available" || value === "downloadable" || value === "downloading") {
    return value;
  }
  return "unavailable";
}

function recognition(): Engine | undefined {
  const w = window as Window & { SpeechRecognition?: Engine; webkitSpeechRecognition?: Engine };
  const engine = w.SpeechRecognition ?? w.webkitSpeechRecognition;
  return typeof engine === "function" && typeof engine.prototype?.start === "function"
    ? engine
    : undefined;
}

function canProbeLocal(engine: Engine): engine is Engine & {
  available: (options: AvailabilityOptions) => Promise<string>;
} {
  if (typeof engine.available !== "function") return false;
  // Chromium 161 headless crashes the renderer inside native SpeechRecognition.available().
  const native = /\[native code\]/.test(Function.prototype.toString.call(engine.available));
  return !(native && /HeadlessChrome\//.test(navigator.userAgent));
}

function recognitionLang(language: string) {
  // Chrome's hi-IN model turns English phrases into Devanagari gibberish
  // ("hello can I get..." -> "hello can i get you e dosh aur kan ka kok").
  // Use en-IN for Hinglish (English + code-switching) and hi-IN for Hindi (Devanagari).
  return language === "hinglish" ? "en-IN" : "hi-IN";
}

function formatTranscript(language: string, text: string) {
  return language === "hinglish" ? toHinglish(text) : text;
}

function composeText(finalText: string, interimText: string) {
  return [finalText.trim(), interimText.trim()].filter(Boolean).join(" ");
}

const unavailable = "Voice input isn’t supported in this browser. Try Chrome or Edge, or type.";
const denied = "Microphone access denied. You can still type.";
const MAX_CAPTURE_MS = 20000;
const STOP_GRACE_MS = 180;
const MAX_AUDIO_BYTES = 750_000;

function pickRecorderMime(): string {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return "";
  }
  for (const candidate of [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4",
  ]) {
    if (MediaRecorder.isTypeSupported(candidate)) return candidate;
  }
  return "";
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const value = typeof reader.result === "string" ? reader.result : "";
      const comma = value.indexOf(",");
      resolve(comma >= 0 ? value.slice(comma + 1) : value);
    };
    reader.onerror = () => reject(reader.error ?? new Error("read failed"));
    reader.readAsDataURL(blob);
  });
}

async function transcribeClip(blob: Blob, language: string): Promise<string | null> {
  try {
    const audio_b64 = await blobToBase64(blob);
    if (!audio_b64 || audio_b64.length > 1_000_000) return null;
    const response = await fetch("/api/voice/transcribe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: AbortSignal.timeout(7000),
      body: JSON.stringify({
        audio_b64,
        mime_type: blob.type || "audio/webm",
        language: language === "hi-IN" ? "hi-IN" : "hinglish",
      }),
    });
    if (!response.ok) return null;
    const data = (await response.json()) as { ok?: unknown; text?: unknown };
    return data.ok === true && typeof data.text === "string" && data.text.trim()
      ? data.text.trim()
      : null;
  } catch {
    return null;
  }
}

function voiceError(code: string) {
  switch (code) {
    case "NotAllowedError":
    case "not-allowed":
    case "service-not-allowed":
      return denied;
    case "language-not-supported":
      return "This language isn’t supported by your browser’s speech service. Choose another or type.";
    case "audio-capture":
    case "NotFoundError":
      return "Microphone unavailable. Check your input device or type.";
    case "no-speech":
      return "No speech detected. Try again or type.";
    case "network":
      return "Speech service unreachable. Check your connection or type.";
    case "aborted":
      return "Listening cancelled.";
    default:
      return "Voice input is unavailable. Type your message instead.";
  }
}

export type VoiceController = ReturnType<typeof useVoice>;

export function useVoice({
  revision,
  disabled,
  hasDraft,
  review,
  onDraft,
  language,
  onLanguage,
}: {
  revision: number;
  language: string;
  onLanguage: (language: string) => void;
  disabled: boolean;
  hasDraft: boolean;
  review: string;
  onDraft: (s: string) => void;
}) {
  const [hasEngine] = useState(() => !!recognition());
  const [localStatus, setLocalStatus] = useState<LocalStatus>("checking");
  // Default Hinglish to browser cloud en-IN (fuller vocabulary than the compact offline pack);
  // keep hi-IN defaulting to low-latency on-device speech when installed.
  const [preferLocal, setPreferLocal] = useState<Record<string, boolean>>({});
  const [preferCloud, setPreferCloud] = useState<Record<string, boolean>>({});
  const [notice, setNotice] = useState("");
  const [listening, setListening] = useState(false);
  const [refining, setRefining] = useState(false);
  const [liveFinal, setLiveFinal] = useState("");
  const [liveInterim, setLiveInterim] = useState("");
  const [speechTick, setSpeechTick] = useState(0);
  const [speaking, setSpeaking] = useState(false);
  const current = useRef<Listener | null>(null);
  const playback = useRef<SpeechSynthesisUtterance | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const finalRef = useRef("");
  const interimRef = useRef("");
  const stopRequestedRef = useRef(false);
  const localStatusRef = useRef<LocalStatus>("checking");
  const localUsedRef = useRef(false);
  const langRef = useRef(language);
  langRef.current = language;
  const allowLocal = language === "hi-IN" ? !preferCloud[language] : !!preferLocal[language];
  const allowLocalRef = useRef(allowLocal);
  allowLocalRef.current = allowLocal;
  const audioLevelRef = useRef(0);
  const audioStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const levelRafRef = useRef(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const mimeRef = useRef("audio/webm");
  const refineGenRef = useRef(0);
  const previewTimerRef = useRef<number | undefined>(undefined);
  const previewGenRef = useRef(0);
  const previewTextRef = useRef("");
  const previewCountRef = useRef(0);
  const previewDoneCountRef = useRef(0);

  const stopPreviewLoop = useCallback(() => {
    previewGenRef.current++;
    clearTimeout(previewTimerRef.current);
    previewTimerRef.current = undefined;
    previewTextRef.current = "";
    previewCountRef.current = 0;
    previewDoneCountRef.current = 0;
  }, []);

  const schedulePreview = useCallback((expected: Listener, delayMs: number) => {
    const gen = previewGenRef.current;
    clearTimeout(previewTimerRef.current);
    previewTimerRef.current = window.setTimeout(() => {
      if (current.current !== expected || previewGenRef.current !== gen) return;
      const rec = recorderRef.current;
      const count = chunksRef.current.length;
      if (rec?.state !== "recording" || count <= previewCountRef.current) {
        schedulePreview(expected, 750);
        return;
      }
      const blob = new Blob(chunksRef.current, { type: mimeRef.current });
      if (blob.size < 256 || blob.size > MAX_AUDIO_BYTES) {
        schedulePreview(expected, 750);
        return;
      }
      previewCountRef.current = count;
      const languageSnapshot = langRef.current;
      void transcribeClip(blob, languageSnapshot).then((refined) => {
        if (current.current !== expected || previewGenRef.current !== gen) return;
        if (refined) {
          const formatted = formatTranscript(languageSnapshot, refined);
          previewTextRef.current = formatted;
          previewDoneCountRef.current = count;
          finalRef.current = formatted;
          interimRef.current = "";
          setLiveFinal(formatted);
          setLiveInterim("");
          setSpeechTick((n) => n + 1);
        }
        schedulePreview(expected, 900);
      });
    }, delayMs);
  }, []);

  const discardRecorder = useCallback(() => {
    const rec = recorderRef.current;
    recorderRef.current = null;
    chunksRef.current = [];
    if (rec && rec.state !== "inactive") {
      rec.ondataavailable = null;
      rec.onstop = null;
      try {
        rec.stop();
      } catch {
        // Already stopped.
      }
    }
  }, []);

  const stopAudioMeter = useCallback(() => {
    cancelAnimationFrame(levelRafRef.current);
    levelRafRef.current = 0;
    audioLevelRef.current = 0;
    const stream = audioStreamRef.current;
    audioStreamRef.current = null;
    if (stream) {
      for (const track of stream.getTracks()) track.stop();
    }
    const ctx = audioCtxRef.current;
    audioCtxRef.current = null;
    void ctx?.close?.().catch(() => {});
  }, []);

  const startAudioMeter = useCallback(
    (expected: Listener, recordAudio: boolean) => {
      if (!navigator.mediaDevices?.getUserMedia || typeof AudioContext === "undefined") return;
      navigator.mediaDevices
        .getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        })
        .then((stream) => {
          if (current.current !== expected) {
            for (const track of stream.getTracks()) track.stop();
            return;
          }
          audioStreamRef.current = stream;
          if (recordAudio && typeof MediaRecorder !== "undefined") {
            try {
              const mime = pickRecorderMime();
              const rec = mime
                ? new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 16000 })
                : new MediaRecorder(stream);
              mimeRef.current = rec.mimeType || mime || "audio/webm";
              chunksRef.current = [];
              rec.ondataavailable = (event) => {
                if (event.data && event.data.size > 0) chunksRef.current.push(event.data);
              };
              rec.start(250);
              recorderRef.current = rec;
              previewTextRef.current = "";
              previewCountRef.current = 0;
              previewDoneCountRef.current = 0;
              schedulePreview(expected, 1200);
            } catch {
              // Best-effort Gemini refinement; browser SpeechRecognition stays active.
            }
          }
          const ctx = new AudioContext();
          audioCtxRef.current = ctx;
          void ctx.resume?.();
          const source = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 256;
          analyser.smoothingTimeConstant = 0.5;
          source.connect(analyser);
          const bins = new Uint8Array(analyser.frequencyBinCount);
          const tick = () => {
            if (current.current !== expected) return;
            analyser.getByteTimeDomainData(bins);
            let sum = 0;
            for (let i = 0; i < bins.length; i++) {
              const v = ((bins[i] ?? 128) - 128) / 128;
              sum += v * v;
            }
            const rms = Math.sqrt(sum / bins.length);
            // Quiet room (~0.015) -> 0, normal voice (~0.12-0.25) -> 0.65-1.0.
            audioLevelRef.current = Math.max(0, Math.min(1, (rms - 0.015) * 6.8));
            levelRafRef.current = requestAnimationFrame(tick);
          };
          levelRafRef.current = requestAnimationFrame(tick);
        })
        .catch(() => {
          // Best-effort orb amplitude and audio refinement; SpeechRecognition reports real mic errors.
        });
    },
    [schedulePreview],
  );

  const updateLocalStatus = useCallback((next: LocalStatus) => {
    localStatusRef.current = next;
    setLocalStatus(next);
  }, []);

  // Probe local SODA packs ahead of click so start() stays synchronous inside the user gesture.
  useEffect(() => {
    let active = true;
    const Engine = recognition();
    if (!Engine || !canProbeLocal(Engine)) {
      updateLocalStatus("unavailable");
      return;
    }
    const target = recognitionLang(language);
    updateLocalStatus("checking");
    Engine.available({ langs: [target], processLocally: true })
      .then((state) => {
        if (active) updateLocalStatus(toLocalStatus(state));
      })
      .catch(() => {
        if (active) updateLocalStatus("unavailable");
      });
    return () => {
      active = false;
    };
  }, [language, updateLocalStatus]);

  const resetLive = useCallback(() => {
    finalRef.current = "";
    interimRef.current = "";
    stopRequestedRef.current = false;
    setLiveFinal("");
    setLiveInterim("");
  }, []);

  const commit = useCallback(
    (text: string) => {
      const cleaned = text.trim();
      if (!cleaned) return setNotice("No speech detected. Try again or type.");
      if (cleaned.length > 500) return setNotice("Try a shorter message or type instead.");
      onDraft(cleaned);
      setNotice("Check the draft before sending.");
    },
    [onDraft],
  );

  const finishCapture = useCallback(
    (fallback: string, allowRefine: boolean) => {
      const doneChunks = previewDoneCountRef.current;
      const doneText = previewTextRef.current;
      const currentChunks = chunksRef.current.length;
      stopPreviewLoop();
      const rec = recorderRef.current;
      recorderRef.current = null;
      if (!rec || !allowRefine || (doneChunks > 0 && currentChunks === doneChunks && doneText)) {
        chunksRef.current = [];
        if (rec && rec.state !== "inactive") {
          rec.ondataavailable = null;
          rec.onstop = null;
          try {
            rec.stop();
          } catch {
            // Already stopped.
          }
        }
        stopAudioMeter();
        resetLive();
        setListening(false);
        commit(doneChunks > 0 && currentChunks === doneChunks && doneText ? doneText : fallback);
        return;
      }

      const gen = ++refineGenRef.current;
      const languageSnapshot = langRef.current;
      const mime = mimeRef.current;
      setListening(false);
      setRefining(true);
      let settled = false;
      const finalize = () => {
        if (settled) return;
        settled = true;
        const parts = chunksRef.current;
        chunksRef.current = [];
        stopAudioMeter();
        if (gen !== refineGenRef.current) return;
        const blob = new Blob(parts, { type: mime });
        if (blob.size < 256 || blob.size > MAX_AUDIO_BYTES) {
          setRefining(false);
          resetLive();
          commit(fallback);
          return;
        }
        void transcribeClip(blob, languageSnapshot).then((refined) => {
          if (gen !== refineGenRef.current) return;
          setRefining(false);
          resetLive();
          commit(refined ? formatTranscript(languageSnapshot, refined) : fallback);
        });
      };
      if (rec.state === "inactive") {
        finalize();
        return;
      }
      const flushTimer = window.setTimeout(finalize, 250);
      rec.onstop = () => {
        clearTimeout(flushTimer);
        finalize();
      };
      try {
        rec.stop();
      } catch {
        clearTimeout(flushTimer);
        finalize();
      }
    },
    [commit, resetLive, stopAudioMeter, stopPreviewLoop],
  );

  const cancel = useCallback(() => {
    const listener = current.current;
    current.current = null;
    refineGenRef.current++;
    stopPreviewLoop();
    clearTimeout(timer.current);
    discardRecorder();
    stopAudioMeter();
    resetLive();
    try {
      listener?.abort();
    } catch {
      setNotice("Check your microphone controls before retrying.");
    }
    setRefining(false);
    setListening(false);
  }, [discardRecorder, resetLive, stopAudioMeter, stopPreviewLoop]);

  const stop = useCallback(() => {
    const r = current.current;
    if (!r) return;
    clearTimeout(timer.current);
    const finishWithCaptured = () => {
      if (current.current !== r) return;
      const captured = composeText(finalRef.current, interimRef.current);
      current.current = null;
      clearTimeout(timer.current);
      try {
        r.abort();
      } catch {
        // Already stopped.
      }
      finishCapture(captured, !localUsedRef.current);
    };
    try {
      if (typeof r.stop === "function") {
        stopRequestedRef.current = true;
        // Wait briefly for final onresult/onend; commit captured words quickly if Chrome stalls.
        timer.current = window.setTimeout(finishWithCaptured, STOP_GRACE_MS);
        r.stop();
        return;
      }
    } catch {
      // Fall through to commit captured words and abort.
    }
    finishWithCaptured();
  }, [finishCapture]);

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

  // Separate effects so an expiring review card never aborts an active microphone stream.
  useEffect(() => {
    if (disabled || hasDraft) cancel();
  }, [disabled, hasDraft, cancel]);

  useEffect(() => {
    if (!review) mute();
  }, [review, mute]);

  useEffect(() => {
    function stopOnHide() {
      if (document.hidden) {
        cancel();
        mute();
      }
    }
    document.addEventListener("visibilitychange", stopOnHide);
    return () => {
      document.removeEventListener("visibilitychange", stopOnHide);
      cancel();
      mute();
    };
  }, [cancel, mute]);

  const lastRevision = useRef(revision);
  useEffect(() => {
    if (revision !== lastRevision.current) {
      lastRevision.current = revision;
      cancel();
      mute();
      setNotice("");
    }
  }, [revision, cancel, mute]);

  function start() {
    if (current.current || disabled || hasDraft) return;
    mute();
    setNotice("");
    resetLive();
    const Engine = recognition();
    if (!Engine) return setNotice(unavailable);
    const useLocal = allowLocalRef.current && localStatusRef.current === "available";
    localUsedRef.current = useLocal;
    try {
      const r = new Engine();
      if ("processLocally" in r) r.processLocally = useLocal;
      r.lang = recognitionLang(language);
      r.continuous = true;
      r.interimResults = true;
      r.maxAlternatives = 1;
      current.current = r;
      // Track finalized segments by index so cumulative updates never duplicate text or drop
      // finalized words when a trailing segment stays non-final.
      const finals = new Map<number, string>();
      r.onresult = (e) => {
        if (current.current !== r) return;
        // Once Gemini has streamed a bilingual Hinglish preview, don't let en-IN overwrite it
        // by dropping Hindi clauses.
        if (previewTextRef.current) {
          setSpeechTick((n) => n + 1);
          return;
        }
        let interim = "";
        for (let i = 0; i < e.results.length; i++) {
          const part = e.results[i];
          const text = part?.[0]?.transcript?.trim() ?? "";
          if (!part || !text) continue;
          if (part.isFinal) {
            finals.set(i, text);
          } else {
            interim = interim ? `${interim} ${text}` : text;
          }
        }
        const finalText = formatTranscript(
          langRef.current,
          [...finals.entries()]
            .sort(([a], [b]) => a - b)
            .map(([, t]) => t)
            .join(" "),
        );
        const formattedInterim = formatTranscript(langRef.current, interim);
        finalRef.current = finalText;
        interimRef.current = formattedInterim;
        setLiveFinal(finalText);
        setLiveInterim(formattedInterim);
        setSpeechTick((n) => n + 1);
      };
      r.onerror = (e) => {
        if (current.current !== r) return;
        if (stopRequestedRef.current && e.error === "aborted") {
          const captured = composeText(finalRef.current, interimRef.current);
          current.current = null;
          clearTimeout(timer.current);
          if (captured || (!localUsedRef.current && recorderRef.current)) {
            return finishCapture(captured, !localUsedRef.current);
          }
          discardRecorder();
          stopAudioMeter();
          resetLive();
          setListening(false);
          return setNotice(voiceError(e.error));
        }
        if (localUsedRef.current && e.error === "language-not-supported") {
          // Never silently downgrade an expected on-device session to vendor cloud speech.
          cancel();
          updateLocalStatus("downloadable");
          const Engine = recognition();
          const target = recognitionLang(language);
          Engine?.available?.({ langs: [target], processLocally: true })
            .then((state) => {
              if (langRef.current === language) updateLocalStatus(toLocalStatus(state));
            })
            .catch(() => {
              if (langRef.current === language) updateLocalStatus("unavailable");
            });
          setNotice("On-device voice unavailable. Tap mic to use browser speech.");
          return;
        }
        cancel();
        setNotice(voiceError(e.error));
      };
      r.onend = () => {
        if (current.current !== r) return;
        const captured = stopRequestedRef.current
          ? composeText(finalRef.current, interimRef.current)
          : finalRef.current;
        current.current = null;
        clearTimeout(timer.current);
        finishCapture(captured, !localUsedRef.current);
      };
      setListening(true);
      timer.current = window.setTimeout(() => {
        if (current.current !== r) return;
        stop();
      }, MAX_CAPTURE_MS);
      r.start();
      // Start orb amplitude meter (and parallel cloud recorder) after r.start() for zero startup delay.
      startAudioMeter(r, !useLocal);
    } catch (e) {
      cancel();
      setNotice(voiceError(e instanceof Error ? e.name : ""));
    }
  }

  function speak() {
    cancel();
    setNotice("");
    try {
      const targetLang = language === "hinglish" ? "en-IN" : "hi-IN";
      const baseLang = targetLang.split("-")[0]?.toLowerCase();
      const synth = window.speechSynthesis;
      const voices =
        synth
          ?.getVoices()
          .filter((v) => v.localService && v.lang.split(/[-_]/)[0]?.toLowerCase() === baseLang) ??
        [];
      const voice =
        voices.find((v) => v.lang === targetLang) ??
        voices.find((v) => v.lang === "en-IN") ??
        voices[0];
      if (!voice || typeof SpeechSynthesisUtterance === "undefined")
        return setNotice(
          language === "hi-IN"
            ? "No local Hindi voice. Read the review above."
            : "No local English voice. Read the review above.",
        );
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

  function installLocal() {
    const Engine = recognition();
    if (!Engine?.install || listening || speaking || localStatusRef.current === "downloading") {
      return;
    }
    const chosen = language;
    const target = recognitionLang(chosen);
    setNotice("");
    updateLocalStatus("downloading");
    // Invoke install() synchronously inside the click gesture per browser requirement.
    Engine.install({ langs: [target], processLocally: true })
      .then(async (installed) => {
        if (langRef.current !== chosen) return;
        let ready = installed;
        if (Engine.available) {
          try {
            ready =
              (await Engine.available({ langs: [target], processLocally: true })) === "available";
          } catch {
            ready = installed;
          }
        }
        if (langRef.current !== chosen) return;
        if (ready) {
          updateLocalStatus("available");
          setPreferLocal((prev) => ({ ...prev, [chosen]: true }));
          setPreferCloud((prev) => ({ ...prev, [chosen]: false }));
          setNotice("On-device voice ready.");
        } else {
          updateLocalStatus("downloadable");
          setNotice("Couldn’t enable on-device voice. Browser speech still works.");
        }
      })
      .catch((e: unknown) => {
        if (langRef.current !== chosen) return;
        const blocked = e instanceof Error && e.name === "NotAllowedError";
        updateLocalStatus(blocked ? "unavailable" : "downloadable");
        setNotice("Couldn’t enable on-device voice. Browser speech still works.");
      });
  }

  return {
    hasEngine,
    localStatus,
    usingLocal: allowLocal && localStatus === "available",
    canToggleLocal: localStatus === "available",
    toggleLocal: () => {
      cancel();
      setNotice("");
      if (language === "hi-IN") {
        setPreferCloud((prev) => ({ ...prev, [language]: !prev[language] }));
      } else {
        setPreferLocal((prev) => ({ ...prev, [language]: !prev[language] }));
      }
    },
    canInstallLocal:
      language === "hi-IN" && localStatus === "downloadable" && !!recognition()?.install,
    installLocal,
    audioLevelRef,
    speechTick,
    disabled: disabled || hasDraft,
    language,
    setLanguage: (next: string) => {
      cancel();
      mute();
      setNotice("");
      onLanguage(next);
    },
    notice,
    listening,
    refining,
    liveFinal,
    liveInterim,
    speaking,
    review,
    toggle: () => (listening ? stop() : start()),
    cancel,
    toggleSpeak: () => (speaking ? mute() : speak()),
  };
}

export function VoiceStatus({ voice }: { voice: VoiceController }) {
  if (voice.listening) {
    const hasWords = !!(voice.liveFinal || voice.liveInterim);
    const modeLabel = voice.usingLocal ? "On-device listening" : "Listening";
    return (
      <div className="voice-live" data-mode="listening">
        <button
          type="button"
          className="voice-orb-btn"
          aria-label="Finish speaking and fill draft"
          title="Tap to finish"
          onClick={voice.toggle}
        >
          <SignalOrb
            state="listening"
            size="lg"
            speechActive={hasWords}
            levelRef={voice.audioLevelRef}
            speechTick={voice.speechTick}
          />
        </button>
        <div className="voice-live-copy">
          <div className="spread voice-live-head">
            <small className="voice-live-label">{modeLabel}</small>
            <button type="button" className="link voice-cancel" onClick={voice.cancel}>
              Cancel
            </button>
          </div>
          <p className="voice-stream">
            {hasWords ? (
              <>
                <span>{voice.liveFinal}</span>
                {voice.liveFinal && voice.liveInterim ? " " : ""}
                {voice.liveInterim && <span className="voice-interim">{voice.liveInterim}</span>}
                <span className="voice-caret" aria-hidden="true" />
              </>
            ) : (
              <span className="voice-interim">
                {voice.language === "hi-IN" ? "Speak in Hindi…" : "Speak in English or Hinglish…"}
              </span>
            )}
          </p>
        </div>
      </div>
    );
  }
  if (voice.refining) {
    const draft = composeText(voice.liveFinal, voice.liveInterim);
    return (
      <div className="voice-live" data-mode="refining">
        <SignalOrb state="thinking" size="lg" speechActive />
        <div className="voice-live-copy">
          <div className="spread voice-live-head">
            <small className="voice-live-label">Refining transcript…</small>
            <button type="button" className="link voice-cancel" onClick={voice.cancel}>
              Cancel
            </button>
          </div>
          <p className="voice-stream voice-interim">
            {draft || "Transcribing Hinglish accurately…"}
          </p>
        </div>
      </div>
    );
  }
  if (voice.speaking) {
    return (
      <div className="voice-live" data-mode="speaking">
        <button
          type="button"
          className="voice-orb-btn"
          aria-label="Stop reading order preview"
          title="Tap to mute"
          onClick={voice.toggleSpeak}
        >
          <SignalOrb state="speaking" size="lg" speechActive />
        </button>
        <div className="voice-live-copy">
          <small className="voice-live-label">Reading order preview</small>
          <p className="voice-stream voice-interim">Tap the orb or Mute to stop playback.</p>
        </div>
      </div>
    );
  }
  if (!voice.notice) return null;
  return (
    <div className="voice-notice">
      <small aria-live="polite">{voice.notice}</small>
    </div>
  );
}

export function VoiceButton({ voice }: { voice: VoiceController }) {
  const label = voice.listening ? "Stop listening" : "Start voice input";
  return (
    <button
      type="button"
      className={voice.listening ? "mic-btn is-listening" : "mic-btn"}
      aria-label={label}
      aria-pressed={voice.listening}
      title={label}
      disabled={!voice.listening && (voice.refining || voice.disabled || !voice.hasEngine)}
      onClick={voice.toggle}
    >
      {voice.listening ? (
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
          <rect x="6" y="6" width="12" height="12" rx="3" />
        </svg>
      ) : (
        <svg
          aria-hidden="true"
          width="19"
          height="19"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
        >
          <rect x="9" y="2" width="6" height="13" rx="3" />
          <path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6" />
        </svg>
      )}
    </button>
  );
}

export function VoiceMeta({ voice }: { voice: VoiceController }) {
  const hint = voice.listening
    ? "Tap mic to finish"
    : !voice.hasEngine
      ? unavailable
      : voice.disabled
        ? "Clear your draft to dictate"
        : voice.localStatus === "downloading"
          ? "Downloading on-device voice…"
          : voice.usingLocal
            ? voice.language === "hinglish"
              ? "On-device English/Hinglish · May miss Hindi words"
              : "On-device speech (हिन्दी Devanagari) · Stays on device"
            : voice.language === "hinglish"
              ? "Smart Hinglish · Audio goes to browser vendor & Gemini"
              : "Smart Hindi (हिन्दी Devanagari) · Audio goes to browser vendor & Gemini";
  return (
    <div className="voice-meta">
      <select
        aria-label="Speech language"
        value={voice.language}
        disabled={voice.listening || voice.refining || voice.speaking}
        onChange={(e) => voice.setLanguage(e.target.value)}
      >
        <option value="hinglish">Hinglish</option>
        <option value="hi-IN">हिन्दी (भारत)</option>
      </select>
      <span className="voice-sep" aria-hidden="true">
        ·
      </span>
      <small aria-live="polite">{hint}</small>
      {voice.canToggleLocal && !voice.listening && (
        <button
          type="button"
          className="link voice-install"
          disabled={voice.speaking}
          onClick={voice.toggleLocal}
        >
          {voice.usingLocal ? "Use browser speech" : "Use on-device"}
        </button>
      )}
      {voice.canInstallLocal && !voice.listening && (
        <button
          type="button"
          className="link voice-install"
          disabled={voice.speaking}
          onClick={voice.installLocal}
        >
          Faster on-device
        </button>
      )}
      {voice.review && (
        <button type="button" className="link voice-read" onClick={voice.toggleSpeak}>
          {voice.speaking ? "Mute" : "Read preview"}
        </button>
      )}
    </div>
  );
}
