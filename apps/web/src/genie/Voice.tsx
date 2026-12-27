import { useCallback, useEffect, useRef, useState } from "react";
import { toHinglish } from "./hinglish.ts";
import { SignalOrb } from "./SignalOrb.tsx";
import { encodeWav16k } from "./wav.ts";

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

function canUseMicRecorder(): boolean {
  return (
    typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices?.getUserMedia === "function" &&
    typeof AudioContext === "function"
  );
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

function formatElapsed(seconds: number) {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const unavailable = "Voice input isn’t supported in this browser. Try Chrome or Edge, or type.";
const denied = "Microphone access denied. You can still type.";
const MAX_CAPTURE_MS = 20000;
const STOP_GRACE_MS = 180;
const MAX_AUDIO_BYTES = 750_000;
const TRANSCRIBE_TIMEOUT_MS = 9000;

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

async function transcribeClip(
  blob: Blob,
  language: string,
  signal: AbortSignal,
): Promise<{ status: "ok"; text: string } | { status: "empty" } | { status: "error" }> {
  try {
    const audio_b64 = await blobToBase64(blob);
    if (!audio_b64 || audio_b64.length > 1_000_000 || signal.aborted) return { status: "error" };
    const response = await fetch("/api/voice/transcribe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        audio_b64,
        mime_type: "audio/wav",
        language: language === "hi-IN" ? "hi-IN" : "hinglish",
      }),
    });
    if (!response.ok) return { status: "error" };
    const data = (await response.json()) as { ok?: unknown; text?: unknown; reason?: unknown };
    if (data.ok === true && typeof data.text === "string" && data.text.trim()) {
      return { status: "ok", text: data.text.trim() };
    }
    return data.reason === "empty" ? { status: "empty" } : { status: "error" };
  } catch {
    return { status: "error" };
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

type AudioGraph = {
  stream: MediaStream;
  ctx: AudioContext;
  source: MediaStreamAudioSourceNode;
  processor: ScriptProcessorNode | null;
  zeroGain: GainNode | null;
  sampleRate: number;
};

export type VoiceController = ReturnType<typeof useVoice>;

export function useVoice({
  revision,
  disabled,
  hasDraft,
  review,
  onDraft,
  language,
  onLanguage,
  serverVoice = false,
}: {
  revision: number;
  language: string;
  onLanguage: (language: string) => void;
  disabled: boolean;
  hasDraft: boolean;
  review: string;
  onDraft: (s: string) => void;
  serverVoice?: boolean;
}) {
  const [hasSpeechApi] = useState(() => !!recognition());
  const [hasMicRecorder] = useState(() => canUseMicRecorder());
  const [localStatus, setLocalStatus] = useState<LocalStatus>("checking");
  // Default Hinglish to cloud speech (fuller bilingual vocabulary than compact offline packs);
  // keep hi-IN defaulting to low-latency on-device speech when installed.
  const [preferLocal, setPreferLocal] = useState<Record<string, boolean>>({});
  const [preferCloud, setPreferCloud] = useState<Record<string, boolean>>({});
  const [notice, setNotice] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [listening, setListening] = useState(false);
  const [refining, setRefining] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [liveFinal, setLiveFinal] = useState("");
  const [liveInterim, setLiveInterim] = useState("");
  const [speechTick, setSpeechTick] = useState(0);
  const [speaking, setSpeaking] = useState(false);
  const current = useRef<Listener | null>(null);
  const playback = useRef<SpeechSynthesisUtterance | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const tickTimer = useRef<number | undefined>(undefined);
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
  const usingLocal = allowLocal && localStatus === "available";
  const serverMode = serverVoice && !usingLocal && hasMicRecorder;
  const hasEngine = serverMode || hasSpeechApi;
  const audioLevelRef = useRef(0);
  const graphRef = useRef<AudioGraph | null>(null);
  const levelRafRef = useRef(0);
  const pcmChunksRef = useRef<Float32Array[]>([]);
  const pcmSamplesRef = useRef(0);
  const serverActiveRef = useRef(false);
  const sessionGenRef = useRef(0);
  const transcribeAbortRef = useRef<AbortController | null>(null);

  const releaseAudio = useCallback(() => {
    cancelAnimationFrame(levelRafRef.current);
    levelRafRef.current = 0;
    audioLevelRef.current = 0;
    clearInterval(tickTimer.current);
    tickTimer.current = undefined;
    const graph = graphRef.current;
    graphRef.current = null;
    if (graph) {
      if (graph.processor) {
        graph.processor.onaudioprocess = null;
        try {
          graph.processor.disconnect();
        } catch {
          // Already disconnected.
        }
      }
      try {
        graph.zeroGain?.disconnect();
        graph.source.disconnect();
      } catch {
        // Already disconnected.
      }
      for (const track of graph.stream.getTracks()) track.stop();
      void graph.ctx.close?.().catch(() => {});
    }
  }, []);

  const startOrbMeter = useCallback((expected: Listener) => {
    if (!canUseMicRecorder()) return;
    navigator.mediaDevices
      .getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
      .then((stream) => {
        if (current.current !== expected) {
          for (const track of stream.getTracks()) track.stop();
          return;
        }
        const ctx = new AudioContext();
        const source = ctx.createMediaStreamSource(stream);
        graphRef.current = {
          stream,
          ctx,
          source,
          processor: null,
          zeroGain: null,
          sampleRate: ctx.sampleRate,
        };
        void ctx.resume?.();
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
          audioLevelRef.current = Math.max(0, Math.min(1, (rms - 0.015) * 6.8));
          levelRafRef.current = requestAnimationFrame(tick);
        };
        levelRafRef.current = requestAnimationFrame(tick);
      })
      .catch(() => {
        // Best-effort orb amplitude; SpeechRecognition reports real mic errors.
      });
  }, []);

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
    setElapsedSec(0);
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

  const cancel = useCallback(() => {
    const listener = current.current;
    current.current = null;
    serverActiveRef.current = false;
    sessionGenRef.current++;
    transcribeAbortRef.current?.abort();
    transcribeAbortRef.current = null;
    pcmChunksRef.current = [];
    pcmSamplesRef.current = 0;
    clearTimeout(timer.current);
    releaseAudio();
    resetLive();
    try {
      listener?.abort();
    } catch {
      setNotice("Check your microphone controls before retrying.");
    }
    setConnecting(false);
    setRefining(false);
    setListening(false);
  }, [releaseAudio, resetLive]);

  const finishServerCapture = useCallback(() => {
    if (!serverActiveRef.current) return;
    serverActiveRef.current = false;
    clearTimeout(timer.current);
    const graph = graphRef.current;
    const sampleRate = graph?.sampleRate ?? 16000;
    const chunks = pcmChunksRef.current;
    pcmChunksRef.current = [];
    pcmSamplesRef.current = 0;
    releaseAudio();
    setConnecting(false);
    setListening(false);

    const wav = encodeWav16k(chunks, sampleRate);
    if (!wav || wav.size < 256 || wav.size > MAX_AUDIO_BYTES) {
      resetLive();
      setNotice("No speech detected. Try again or type.");
      return;
    }
    const gen = ++sessionGenRef.current;
    const languageSnapshot = langRef.current;
    setRefining(true);
    transcribeAbortRef.current?.abort();
    const controller = new AbortController();
    transcribeAbortRef.current = controller;
    const timeout = window.setTimeout(() => controller.abort(), TRANSCRIBE_TIMEOUT_MS);
    void transcribeClip(wav, languageSnapshot, controller.signal).then((result) => {
      clearTimeout(timeout);
      if (transcribeAbortRef.current === controller) transcribeAbortRef.current = null;
      if (gen !== sessionGenRef.current) return;
      setRefining(false);
      resetLive();
      if (result.status === "ok") {
        commit(formatTranscript(languageSnapshot, result.text));
      } else if (result.status === "empty") {
        setNotice("No speech detected. Try again or type.");
      } else {
        setNotice("Couldn’t transcribe audio. Try again or type.");
      }
    });
  }, [commit, releaseAudio, resetLive]);

  const stop = useCallback(() => {
    if (serverActiveRef.current) {
      finishServerCapture();
      return;
    }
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
      releaseAudio();
      resetLive();
      setListening(false);
      commit(captured);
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
  }, [commit, finishServerCapture, releaseAudio, resetLive]);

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

  function startServerCapture() {
    const gen = ++sessionGenRef.current;
    setConnecting(true);
    navigator.mediaDevices
      .getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
      .then(async (stream) => {
        if (gen !== sessionGenRef.current) {
          for (const track of stream.getTracks()) track.stop();
          return;
        }
        let ctx: AudioContext;
        try {
          ctx = new AudioContext({ sampleRate: 16_000 });
        } catch {
          ctx = new AudioContext();
        }
        const source = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 256;
        analyser.smoothingTimeConstant = 0.5;
        // Single microphone pipeline: record raw mono PCM directly with zero WASAPI contention.
        const processor = ctx.createScriptProcessor(4096, 1, 1);
        const zeroGain = ctx.createGain();
        zeroGain.gain.value = 0;
        const sampleRate = ctx.sampleRate;
        const maxInputSamples = sampleRate * 20;
        pcmChunksRef.current = [];
        pcmSamplesRef.current = 0;
        processor.onaudioprocess = (event) => {
          if (!serverActiveRef.current || pcmSamplesRef.current >= maxInputSamples) return;
          const channel = event.inputBuffer.getChannelData(0);
          const remaining = maxInputSamples - pcmSamplesRef.current;
          const copy = new Float32Array(Math.min(channel.length, remaining));
          copy.set(channel.subarray(0, copy.length));
          pcmChunksRef.current.push(copy);
          pcmSamplesRef.current += copy.length;
        };
        graphRef.current = { stream, ctx, source, processor, zeroGain, sampleRate };
        await ctx.resume?.().catch(() => {});
        if (gen !== sessionGenRef.current) {
          releaseAudio();
          return;
        }
        source.connect(analyser);
        source.connect(processor);
        processor.connect(zeroGain);
        zeroGain.connect(ctx.destination);
        serverActiveRef.current = true;
        setConnecting(false);
        setListening(true);
        const startedAt = Date.now();
        setElapsedSec(0);
        tickTimer.current = window.setInterval(() => {
          setElapsedSec(Math.floor((Date.now() - startedAt) / 1000));
        }, 500);
        timer.current = window.setTimeout(() => {
          if (gen === sessionGenRef.current && serverActiveRef.current) finishServerCapture();
        }, MAX_CAPTURE_MS);
        const bins = new Uint8Array(analyser.frequencyBinCount);
        const tick = () => {
          if (gen !== sessionGenRef.current || !serverActiveRef.current) return;
          analyser.getByteTimeDomainData(bins);
          let sum = 0;
          for (let i = 0; i < bins.length; i++) {
            const v = ((bins[i] ?? 128) - 128) / 128;
            sum += v * v;
          }
          const rms = Math.sqrt(sum / bins.length);
          audioLevelRef.current = Math.max(0, Math.min(1, (rms - 0.015) * 6.8));
          levelRafRef.current = requestAnimationFrame(tick);
        };
        levelRafRef.current = requestAnimationFrame(tick);
      })
      .catch((e: unknown) => {
        if (gen !== sessionGenRef.current) return;
        cancel();
        setNotice(voiceError(e instanceof Error ? e.name : ""));
      });
  }

  function start() {
    if (
      current.current ||
      serverActiveRef.current ||
      connecting ||
      refining ||
      disabled ||
      hasDraft
    ) {
      return;
    }
    mute();
    setNotice("");
    resetLive();
    const useLocal = allowLocalRef.current && localStatusRef.current === "available";
    localUsedRef.current = useLocal;
    if (serverVoice && !useLocal && hasMicRecorder) {
      startServerCapture();
      return;
    }
    const Engine = recognition();
    if (!Engine) return setNotice(unavailable);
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
          releaseAudio();
          resetLive();
          setListening(false);
          if (captured) {
            commit(captured);
            return;
          }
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
        releaseAudio();
        resetLive();
        setListening(false);
        commit(captured);
      };
      setListening(true);
      timer.current = window.setTimeout(() => {
        if (current.current !== r) return;
        stop();
      }, MAX_CAPTURE_MS);
      r.start();
      // Only drive orb amplitude when SpeechRecognition is running (no duplicate recorder).
      startOrbMeter(r);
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
    if (
      !Engine?.install ||
      connecting ||
      listening ||
      speaking ||
      localStatusRef.current === "downloading"
    ) {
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
    serverMode,
    localStatus,
    usingLocal,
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
    connecting,
    listening,
    refining,
    elapsedSec,
    liveFinal,
    liveInterim,
    speaking,
    review,
    toggle: () => (connecting ? cancel() : listening ? stop() : start()),
    cancel,
    toggleSpeak: () => (speaking ? mute() : speak()),
  };
}

export function VoiceStatus({ voice }: { voice: VoiceController }) {
  if (voice.connecting) {
    return (
      <div className="voice-live" data-mode="connecting">
        <SignalOrb state="idle" size="lg" speechActive={false} />
        <div className="voice-live-copy">
          <div className="spread voice-live-head">
            <small className="voice-live-label">Opening microphone…</small>
            <button type="button" className="link voice-cancel" onClick={voice.cancel}>
              Cancel
            </button>
          </div>
          <p className="voice-stream voice-interim">Wait a moment before speaking.</p>
        </div>
      </div>
    );
  }
  if (voice.listening) {
    const hasWords = !!(voice.liveFinal || voice.liveInterim);
    const modeLabel = voice.serverMode
      ? `Recording · ${formatElapsed(voice.elapsedSec)}`
      : voice.usingLocal
        ? "On-device listening"
        : "Listening";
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
            speechActive={voice.serverMode || hasWords}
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
                {voice.serverMode
                  ? voice.language === "hi-IN"
                    ? "Speak in Hindi… Tap Stop when done."
                    : "Speak in English or Hinglish… Tap Stop when done."
                  : voice.language === "hi-IN"
                    ? "Speak in Hindi…"
                    : "Speak in English or Hinglish…"}
              </span>
            )}
          </p>
        </div>
      </div>
    );
  }
  if (voice.refining) {
    return (
      <div className="voice-live" data-mode="refining">
        <SignalOrb state="thinking" size="lg" speechActive />
        <div className="voice-live-copy">
          <div className="spread voice-live-head">
            <small className="voice-live-label">Finalizing transcript…</small>
            <button type="button" className="link voice-cancel" onClick={voice.cancel}>
              Cancel
            </button>
          </div>
          <p className="voice-stream voice-interim">
            {voice.language === "hi-IN"
              ? "Transcribing Hindi cleanly…"
              : "Transcribing Hinglish cleanly…"}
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
  const active = voice.listening || voice.connecting;
  const label = voice.connecting
    ? "Cancel voice input"
    : voice.listening
      ? "Stop listening"
      : "Start voice input";
  return (
    <button
      type="button"
      className={active ? "mic-btn is-listening" : "mic-btn"}
      aria-label={label}
      aria-pressed={active}
      title={label}
      disabled={!active && (voice.refining || voice.disabled || !voice.hasEngine)}
      onClick={voice.toggle}
    >
      {active ? (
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
  const busy = voice.connecting || voice.listening || voice.refining;
  const hint = voice.connecting
    ? "Opening mic…"
    : voice.listening
      ? "Tap mic to finish"
      : !voice.hasEngine
        ? unavailable
        : voice.disabled
          ? "Clear your draft to dictate"
          : voice.localStatus === "downloading"
            ? "Downloading on-device voice…"
            : voice.usingLocal
              ? voice.language === "hinglish"
                ? "On-device Hinglish · Stays on device"
                : "On-device Hindi · Stays on device"
              : voice.serverMode
                ? voice.language === "hinglish"
                  ? "Smart Hinglish · Gemini voice"
                  : "Smart Hindi · Gemini voice"
                : voice.language === "hinglish"
                  ? "Smart Hinglish · Browser + Gemini"
                  : "Smart Hindi · Browser + Gemini";
  return (
    <div className="voice-meta">
      <select
        aria-label="Speech language"
        value={voice.language}
        disabled={busy || voice.speaking}
        onChange={(e) => voice.setLanguage(e.target.value)}
      >
        <option value="hinglish">Hinglish</option>
        <option value="hi-IN">हिन्दी (भारत)</option>
      </select>
      <span className="voice-sep" aria-hidden="true">
        ·
      </span>
      <small
        aria-live="polite"
        title={
          voice.usingLocal
            ? "Audio stays on this device."
            : voice.serverMode
              ? "Audio goes to Google Gemini for transcription."
              : "Audio goes to your browser speech vendor."
        }
      >
        {hint}
      </small>
      {voice.canToggleLocal && !busy && (
        <button
          type="button"
          className="link voice-install"
          disabled={voice.speaking}
          onClick={voice.toggleLocal}
        >
          {voice.usingLocal ? "Use browser speech" : "Use on-device"}
        </button>
      )}
      {voice.canInstallLocal && !busy && (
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
