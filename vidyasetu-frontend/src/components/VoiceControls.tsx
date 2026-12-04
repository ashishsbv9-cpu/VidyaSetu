import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { cleanTextForSpeech } from "../utils/speechText";
import type { Language } from "../types";

const MAX_RECORD_MS = 30_000;

const LOCALE_MAP: Record<Language, string> = {
  en: "en-IN",
  hi: "hi-IN",
  kn: "kn-IN",
};

const VOICE_UI: Record<
  Language,
  {
    speak: string;
    stopTranscribe: string;
    transcribing: string;
    listen: string;
    stopAudio: string;
    loadingAudio: string;
    noMic: string;
    micDenied: string;
    emptyAudio: string;
    noBrowserVoice: string;
  }
> = {
  en: {
    speak: "🎙️ Speak Question",
    stopTranscribe: "⏹️ Stop & Transcribe",
    transcribing: "Transcribing...",
    listen: "🔊 Listen",
    stopAudio: "⏹️ Stop",
    loadingAudio: "Loading audio...",
    noMic: "Microphone recording is not supported in this browser.",
    micDenied: "Microphone permission was denied.",
    emptyAudio: "No audio captured. Please try speaking again.",
    noBrowserVoice:
      "No English voice installed in this browser/OS. Configure PIPER_MODEL_EN for offline audio.",
  },
  hi: {
    speak: "🎙️ बोलकर पूछें",
    stopTranscribe: "⏹️ रोकें और लिखें",
    transcribing: "लिखा जा रहा है...",
    listen: "🔊 सुनें",
    stopAudio: "⏹️ रोकें",
    loadingAudio: "ऑडियो लोड हो रहा है...",
    noMic: "इस ब्राउज़र में माइक्रोफ़ोन रिकॉर्डिंग समर्थित नहीं है।",
    micDenied: "माइक्रोफ़ोन की अनुमति नहीं मिली।",
    emptyAudio: "कोई आवाज़ रिकॉर्ड नहीं हुई। कृपया फिर से बोलें।",
    noBrowserVoice:
      "इस डिवाइस पर हिंदी आवाज़ (TTS) उपलब्ध नहीं है। कृपया हिंदी वॉइस या PIPER_MODEL_HI सेट करें।",
  },
  kn: {
    speak: "🎙️ ಮಾತನಾಡಿ ಕೇಳಿ",
    stopTranscribe: "⏹️ ನಿಲ್ಲಿಸಿ ಮತ್ತು ಬರೆಯಿರಿ",
    transcribing: "ಪಠ್ಯಕ್ಕೆ ಬದಲಾಯಿಸಲಾಗುತ್ತಿದೆ...",
    listen: "🔊 ಕೇಳಿ",
    stopAudio: "⏹️ ನಿಲ್ಲಿಸಿ",
    loadingAudio: "ಧ್ವನಿ ಸಿದ್ಧವಾಗುತ್ತಿದೆ...",
    noMic: "ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಮೈಕ್ರೋಫೋನ್ ರೆಕಾರ್ಡಿಂಗ್ ಲಭ್ಯವಿಲ್ಲ.",
    micDenied: "ಮೈಕ್ರೋಫೋನ್ ಅನುಮತಿ ನಿರಾಕರಿಸಲಾಗಿದೆ.",
    emptyAudio: "ಯಾವುದೇ ಧ್ವನಿ ದಾಖಲಾಗಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    noBrowserVoice:
      "ಈ ಸಾಧನದಲ್ಲಿ ಕನ್ನಡ ಧ್ವನಿ (TTS) ಸ್ಥಾಪಿಸಲಾಗಿಲ್ಲ. ಕನ್ನಡ ಧ್ವನಿ ಅಥವಾ KANNADA_TTS_CMD ಅನ್ನು ಹೊಂದಿಸಿ.",
  },
};

interface VoiceInputButtonProps {
  language: Language;
  studentId?: string;
  disabled?: boolean;
  onTranscript: (text: string) => void;
  onStatus?: (message: string) => void;
}

export function VoiceInputButton({
  language,
  studentId,
  disabled = false,
  onTranscript,
  onStatus,
}: VoiceInputButtonProps) {
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [hint, setHint] = useState("");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const timerRef = useRef<number | null>(null);

  const ui = VOICE_UI[language] || VOICE_UI.en;

  const reportHint = (msg: string) => {
    setHint(msg);
    if (onStatus) onStatus(msg);
  };

  const cleanupMedia = () => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    recorderRef.current = null;
  };

  useEffect(() => {
    return () => {
      if (recorderRef.current && recorderRef.current.state === "recording") {
        recorderRef.current.stop();
      }
      cleanupMedia();
    };
  }, []);

  const stopRecording = () => {
    if (recorderRef.current && recorderRef.current.state === "recording") {
      recorderRef.current.stop();
    }
    setRecording(false);
  };

  const startRecording = async () => {
    if (disabled || transcribing) return;
    reportHint("");

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      reportHint(ui.noMic);
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];

      const mimeType = MediaRecorder.isTypeSupported("audio/webm")
        ? "audio/webm"
        : "";
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);
      recorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) {
          chunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = async () => {
        const blobType = recorder.mimeType || "audio/webm";
        const recordedBlob = new Blob(chunksRef.current, { type: blobType });
        cleanupMedia();
        setRecording(false);

        if (recordedBlob.size === 0) {
          reportHint(ui.emptyAudio);
          return;
        }

        setTranscribing(true);
        try {
          const res = await api.transcribeVoice(recordedBlob, language, studentId);
          if (res.available && res.text.trim()) {
            onTranscript(res.text.trim());
            reportHint("");
          } else {
            reportHint(res.message || ui.emptyAudio);
          }
        } catch (err: unknown) {
          reportHint(
            err instanceof Error ? err.message : "Voice transcription failed."
          );
        } finally {
          setTranscribing(false);
        }
      };

      recorder.start();
      setRecording(true);
      timerRef.current = window.setTimeout(() => {
        stopRecording();
      }, MAX_RECORD_MS);
    } catch {
      cleanupMedia();
      setRecording(false);
      reportHint(ui.micDenied);
    }
  };

  return (
    <div style={{ display: "inline-flex", flexDirection: "column", gap: "4px" }}>
      <button
        type="button"
        disabled={disabled || transcribing}
        onClick={recording ? stopRecording : startRecording}
        className={`btn btn-sm ${recording ? "btn-danger" : ""}`}
        title={recording ? ui.stopTranscribe : ui.speak}
      >
        {transcribing
          ? ui.transcribing
          : recording
          ? ui.stopTranscribe
          : ui.speak}
      </button>
      {hint && (
        <span className="muted" style={{ fontSize: "0.72rem", maxWidth: "280px" }}>
          {hint}
        </span>
      )}
    </div>
  );
}

interface VoiceListenButtonProps {
  text: string;
  language: Language;
  studentId?: string;
}

export function VoiceListenButton({
  text,
  language,
  studentId,
}: VoiceListenButtonProps) {
  const [speaking, setSpeaking] = useState(false);
  const [loadingAudio, setLoadingAudio] = useState(false);
  const [hint, setHint] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);

  const ui = VOICE_UI[language] || VOICE_UI.en;

  const stopPlayback = () => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  };

  useEffect(() => {
    return () => {
      stopPlayback();
    };
  }, []);

  const speakWithBrowser = (spokenText: string, lang: Language) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setHint(ui.noBrowserVoice);
      return;
    }

    const sanitized = cleanTextForSpeech(spokenText, lang);
    if (!sanitized) return;

    const synth = window.speechSynthesis;
    const targetLocale = LOCALE_MAP[lang] || "en-IN";
    const voices = synth.getVoices();
    const matchedVoice =
      lang === "en"
        ? voices.find((v) => v.lang.toLowerCase() === "en-in") ||
          voices.find((v) => v.lang.toLowerCase() === "en-us") ||
          voices.find((v) => v.lang.toLowerCase().startsWith("en-"))
        : voices.find((v) => v.lang.toLowerCase() === targetLocale.toLowerCase()) ||
          voices.find((v) => v.lang.toLowerCase().startsWith(`${lang}-`)) ||
          voices.find((v) => v.lang.toLowerCase() === lang);

    if (voices.length > 0 && !matchedVoice && lang !== "en") {
      setHint(ui.noBrowserVoice);
      return;
    }

    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(sanitized);
    utterance.lang = matchedVoice?.lang || targetLocale;
    if (matchedVoice) {
      utterance.voice = matchedVoice;
    }
    utterance.rate = 0.95;
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => {
      setSpeaking(false);
      setHint(ui.noBrowserVoice);
    };
    setSpeaking(true);
    synth.speak(utterance);
  };

  const handleToggle = async () => {
    if (speaking) {
      stopPlayback();
      return;
    }
    const sanitized = cleanTextForSpeech(text, language);
    if (!sanitized) return;

    setHint("");
    setLoadingAudio(true);
    try {
      const res = await api.synthesizeSpeech(sanitized, language, studentId);
      if (res.available) {
        const url = URL.createObjectURL(res.audioBlob);
        audioUrlRef.current = url;
        const audio = new Audio(url);
        audioRef.current = audio;
        audio.onended = () => {
          stopPlayback();
        };
        audio.onerror = () => {
          stopPlayback();
          speakWithBrowser(sanitized, language);
        };
        setSpeaking(true);
        await audio.play();
        return;
      }
      speakWithBrowser(res.cleaned_text || sanitized, language);
    } catch {
      speakWithBrowser(sanitized, language);
    } finally {
      setLoadingAudio(false);
    }
  };

  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
      <button
        type="button"
        disabled={loadingAudio || !text.trim()}
        onClick={handleToggle}
        className="btn btn-sm"
      >
        {loadingAudio ? ui.loadingAudio : speaking ? ui.stopAudio : ui.listen}
      </button>
      {hint && (
        <span className="muted" style={{ fontSize: "0.72rem" }}>
          {hint}
        </span>
      )}
    </span>
  );
}
