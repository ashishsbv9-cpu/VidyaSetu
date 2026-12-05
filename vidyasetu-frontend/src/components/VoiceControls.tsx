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
    recordingHint: string;
    listen: string;
    stopAudio: string;
    loadingAudio: string;
    noMic: string;
    micDenied: string;
    micNotFound: string;
    micBusy: string;
    emptyAudio: string;
    noBrowserVoice: string;
  }
> = {
  en: {
    speak: "🎙️ Speak Question",
    stopTranscribe: "⏹️ Stop & Transcribe",
    transcribing: "⏳ Transcribing...",
    recordingHint: "Recording... click Stop & Transcribe when done.",
    listen: "🔊 Listen",
    stopAudio: "⏹️ Stop",
    loadingAudio: "Loading audio...",
    noMic:
      "Microphone recording requires HTTPS or localhost in this browser. You can type your question above.",
    micDenied:
      "Microphone access is blocked. Click the lock/site-settings icon in your browser's address bar → set Microphone to Allow → then click Speak Question again, or type your question.",
    micNotFound:
      "No microphone was detected. Connect a microphone or type your question above.",
    micBusy:
      "Microphone is busy in another app. Close it and click Speak Question to retry.",
    emptyAudio: "No audio captured. Please try speaking again.",
    noBrowserVoice:
      "No English voice installed in this browser/OS. Configure PIPER_EN_MODEL for offline audio.",
  },
  hi: {
    speak: "🎙️ बोलकर पूछें",
    stopTranscribe: "⏹️ रोकें और लिखें",
    transcribing: "⏳ लिखा जा रहा है...",
    recordingHint: "रिकॉर्डिंग चालू है... पूरा होने पर 'रोकें और लिखें' दबाएँ।",
    listen: "🔊 सुनें",
    stopAudio: "⏹️ रोकें",
    loadingAudio: "ऑडियो लोड हो रहा है...",
    noMic:
      "इस ब्राउज़र में माइक्रोफ़ोन रिकॉर्डिंग के लिए HTTPS या localhost आवश्यक है। आप ऊपर टाइप भी कर सकते हैं।",
    micDenied:
      "माइक्रोफ़ोन अनुमति ब्लॉक है। ब्राउज़र के एड्रेस बार में लॉक/साइट-सेटिंग्स आइकन पर क्लिक करें → Microphone को Allow करें → फिर से 'बोलकर पूछें' दबाएँ, या ऊपर टाइप करें।",
    micNotFound:
      "कोई माइक्रोफ़ोन नहीं मिला। माइक्रोफ़ोन जोड़ें या ऊपर अपना प्रश्न टाइप करें।",
    micBusy:
      "माइक्रोफ़ोन किसी अन्य ऐप में उपयोग हो रहा है। उसे बंद करके पुनः प्रयास करें।",
    emptyAudio: "कोई आवाज़ रिकॉर्ड नहीं हुई। कृपया फिर से बोलें।",
    noBrowserVoice:
      "इस डिवाइस पर हिंदी आवाज़ (TTS) उपलब्ध नहीं है। कृपया हिंदी वॉइस या PIPER_HI_MODEL सेट करें।",
  },
  kn: {
    speak: "🎙️ ಮಾತನಾಡಿ ಕೇಳಿ",
    stopTranscribe: "⏹️ ನಿಲ್ಲಿಸಿ ಮತ್ತು ಬರೆಯಿರಿ",
    transcribing: "⏳ ಪಠ್ಯಕ್ಕೆ ಬದಲಾಯಿಸಲಾಗುತ್ತಿದೆ...",
    recordingHint: "ರೆಕಾರ್ಡಿಂಗ್ ನಡೆಯುತ್ತಿದೆ... ಮುಗಿದ ನಂತರ 'ನಿಲ್ಲಿಸಿ ಮತ್ತು ಬರೆಯಿರಿ' ಒತ್ತಿರಿ.",
    listen: "🔊 ಕೇಳಿ",
    stopAudio: "⏹️ ನಿಲ್ಲಿಸಿ",
    loadingAudio: "ಧ್ವನಿ ಸಿದ್ಧವಾಗುತ್ತಿದೆ...",
    noMic:
      "ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಮೈಕ್ರೋಫೋನ್ ರೆಕಾರ್ಡಿಂಗ್‌ಗೆ HTTPS ಅಥವಾ localhost ಅಗತ್ಯವಿದೆ. ನೀವು ಮೇಲೆ ಟೈಪ್ ಮಾಡಬಹುದು.",
    micDenied:
      "ಮೈಕ್ರೋಫೋನ್ ಅನುಮತಿ ನಿರಾಕರಿಸಲಾಗಿದೆ. ಬ್ರೌಸರ್ ವಿಳಾಸ ಪಟ್ಟಿಯಲ್ಲಿರುವ ಲಾಕ್/ಸೈಟ್-ಸೆಟ್ಟಿಂಗ್ಸ್ ಐಕಾನ್ ಒತ್ತಿ → Microphone ಅನ್ನು Allow ಮಾಡಿ → ನಂತರ 'ಮಾತನಾಡಿ ಕೇಳಿ' ಮತ್ತೆ ಒತ್ತಿರಿ, ಅಥವಾ ಮೇಲೆ ಟೈಪ್ ಮಾಡಿ.",
    micNotFound:
      "ಯಾವುದೇ ಮೈಕ್ರೋಫೋನ್ ಕಂಡುಬಂದಿಲ್ಲ. ಮೈಕ್ರೋಫೋನ್ ಸಂಪರ್ಕಿಸಿ ಅಥವಾ ಮೇಲೆ ಟೈಪ್ ಮಾಡಿ.",
    micBusy:
      "ಮೈಕ್ರೋಫೋನ್ ಮತ್ತೊಂದು ಆ್ಯಪ್‌ನಲ್ಲಿ ಬಳಕೆಯಲ್ಲಿದೆ. ಅದನ್ನು ಮುಚ್ಚಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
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
      reportHint(ui.recordingHint);
      timerRef.current = window.setTimeout(() => {
        stopRecording();
      }, MAX_RECORD_MS);
    } catch (err: unknown) {
      cleanupMedia();
      setRecording(false);
      const errName = err instanceof DOMException ? err.name : "";
      if (errName === "NotFoundError" || errName === "DevicesNotFoundError") {
        reportHint(ui.micNotFound);
      } else if (errName === "NotReadableError" || errName === "TrackStartError") {
        reportHint(ui.micBusy);
      } else {
        reportHint(ui.micDenied);
      }
    }
  };

  return (
    <div style={{ display: "inline-flex", flexDirection: "column", gap: "4px", alignItems: "flex-end" }}>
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
        <div
          className="muted"
          style={{
            fontSize: "0.72rem",
            maxWidth: "320px",
            display: "flex",
            alignItems: "flex-start",
            gap: "6px",
            background: recording ? "var(--primary-soft)" : "#f8fafc",
            border: "1px solid var(--border)",
            borderRadius: "8px",
            padding: "6px 8px",
          }}
        >
          <span>{hint}</span>
          {!recording && (
            <button
              type="button"
              onClick={() => reportHint("")}
              aria-label="Dismiss voice message"
              style={{
                border: "none",
                background: "transparent",
                cursor: "pointer",
                padding: 0,
                lineHeight: 1,
                color: "var(--muted)",
                fontWeight: 700,
              }}
            >
              ×
            </button>
          )}
        </div>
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
