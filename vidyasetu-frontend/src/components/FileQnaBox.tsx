import { useState } from "react";
import { api } from "../api";
import { InteractiveVisual } from "./InteractiveVisual";
import { VoiceInputButton, VoiceListenButton } from "./VoiceControls";
import type {
  AnswerLanguage,
  FollowupHistoryTurn,
  VisualSpec,
} from "../types";

interface QnaEntry {
  id: number;
  syllabusFile: string;
  questionId: number | null;
  question: string;
  answer: string;
  citation: string;
  language: AnswerLanguage;
  route: string;
  latencyMs: number;
  visualSpec?: VisualSpec | null;
}

export interface ActiveQuizContext {
  sessionId: number | null;
  questionId: number;
  chosenOptionIndex: number | null;
  misconceptionId: string | null;
  answered: boolean;
  isCorrect: boolean | null;
}

interface FileQnaBoxProps {
  syllabusFile: string;
  displayFilename?: string;
  classroomId?: string | null;
  studentId?: string;
  defaultLanguage?: AnswerLanguage;
  activeQuiz?: ActiveQuizContext | null;
}

const LANG_OPTIONS: Array<{ code: AnswerLanguage; label: string }> = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिंदी (Hindi)" },
  { code: "kn", label: "ಕನ್ನಡ (Kannada)" },
];

const STARTER_CHIPS: Record<
  AnswerLanguage,
  {
    pre: string[];
    wrong: string[];
    correct: string[];
  }
> = {
  en: {
    pre: [
      "Give me a hint",
      "Explain this concept simply",
      "Show me a real-life example",
    ],
    wrong: [
      "Why is my answer wrong?",
      "Show me a real-life example",
      "Explain step-by-step",
    ],
    correct: [
      "Why does this work?",
      "Show me a real-life example",
      "Give me a quick recap",
    ],
  },
  hi: {
    pre: [
      "मुझे एक संकेत दें",
      "इस अवधारणा को सरलता से समझाएँ",
      "रोज़मर्रा का उदाहरण दिखाएँ",
    ],
    wrong: [
      "मेरा उत्तर गलत क्यों है?",
      "रोज़मर्रा का उदाहरण दिखाएँ",
      "चरण-दर-चरण समझाएँ",
    ],
    correct: [
      "यह उत्तर सही क्यों है?",
      "रोज़मर्रा का उदाहरण दिखाएँ",
      "संक्षेप में दोहराएँ",
    ],
  },
  kn: {
    pre: [
      "ಒಂದು ಸುಳಿವು ನೀಡಿ",
      "ಈ ಪರಿಕಲ್ಪನೆಯನ್ನು ಸರಳವಾಗಿ ವಿವರಿಸಿ",
      "ನಿಜ ಜೀವನದ ಉದಾಹರಣೆ ತೋರಿಸಿ",
    ],
    wrong: [
      "ನನ್ನ ಉತ್ತರ ಏಕೆ ತಪ್ಪಾಗಿದೆ?",
      "ನಿಜ ಜೀವನದ ಉದಾಹರಣೆ ತೋರಿಸಿ",
      "ಹಂತ ಹಂತವಾಗಿ ವಿವರಿಸಿ",
    ],
    correct: [
      "ಈ ಉತ್ತರ ಏಕೆ ಸರಿಯಾಗಿದೆ?",
      "ನಿಜ ಜೀವನದ ಉದಾಹರಣೆ ತೋರಿಸಿ",
      "ಸಂಕ್ಷಿಪ್ತ ಸಾರಾಂಶ ನೀಡಿ",
    ],
  },
};

export function FileQnaBox({
  syllabusFile,
  displayFilename,
  classroomId = null,
  studentId = "student",
  defaultLanguage = "en",
  activeQuiz = null,
}: FileQnaBoxProps) {
  const shownFileLabel = displayFilename || syllabusFile;
  const [langOverride, setLangOverride] = useState<{
    base: AnswerLanguage;
    chosen: AnswerLanguage;
  } | null>(null);
  const answerLang =
    langOverride && langOverride.base === defaultLanguage
      ? langOverride.chosen
      : defaultLanguage;

  const [questionText, setQuestionText] = useState("");
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState("");
  const [history, setHistory] = useState<QnaEntry[]>([]);
  const [suggestedState, setSuggestedState] = useState<{
    questionId: number;
    lang: AnswerLanguage;
    chips: string[];
  } | null>(null);

  const submitQuestion = async (rawText: string) => {
    const trimmed = rawText.trim();
    if (!syllabusFile || trimmed.length < 2 || asking) return;

    setAsking(true);
    setAskError("");
    try {
      if (activeQuiz) {
        const recentEntries = history
          .filter(
            (item) =>
              item.syllabusFile === syllabusFile &&
              item.questionId === activeQuiz.questionId
          )
          .slice(0, 3)
          .reverse();
        const turns: FollowupHistoryTurn[] = [];
        for (const item of recentEntries) {
          turns.push({ role: "student", content: item.question });
          turns.push({ role: "tutor", content: item.answer });
        }

        const res = await api.askTutorFollowup({
          student_id: studentId,
          session_id: activeQuiz.sessionId,
          question_id: activeQuiz.questionId,
          user_message: trimmed,
          chosen_option_index: activeQuiz.chosenOptionIndex,
          misconception_id: activeQuiz.misconceptionId,
          language: answerLang,
          source_filename: syllabusFile,
          classroom_id: classroomId || undefined,
          history: turns,
        });

        setHistory((prev) => [
          {
            id: Date.now(),
            syllabusFile,
            questionId: activeQuiz.questionId,
            question: trimmed,
            answer: res.reply,
            citation: res.citation,
            language: answerLang,
            route: res.route,
            latencyMs: res.latency_ms,
            visualSpec: res.visual_spec,
          },
          ...prev,
        ]);
        setSuggestedState({
          questionId: activeQuiz.questionId,
          lang: answerLang,
          chips: res.suggested_followups || [],
        });
      } else {
        const res = await api.askFileQuestion(
          studentId,
          syllabusFile,
          trimmed,
          answerLang,
          { classroom_id: classroomId || undefined }
        );
        setHistory((prev) => [
          {
            id: Date.now(),
            syllabusFile: res.syllabus_file,
            questionId: null,
            question: trimmed,
            answer: res.answer,
            citation: res.citation,
            language: res.language,
            route: res.route,
            latencyMs: res.latency_ms,
            visualSpec: res.visual_spec,
          },
          ...prev,
        ]);
      }
      setQuestionText("");
    } catch (err: unknown) {
      setAskError(
        err instanceof Error ? err.message : "Failed to get answer from AI tutor"
      );
    } finally {
      setAsking(false);
    }
  };

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitQuestion(questionText);
  };

  const fileHistory = history.filter(
    (item) => item.syllabusFile === syllabusFile
  );

  const chipBank = STARTER_CHIPS[answerLang] || STARTER_CHIPS.en;
  const fallbackChips = activeQuiz
    ? !activeQuiz.answered
      ? chipBank.pre
      : activeQuiz.isCorrect
      ? chipBank.correct
      : chipBank.wrong
    : [];
  const chipsToShow = activeQuiz
    ? suggestedState &&
      suggestedState.questionId === activeQuiz.questionId &&
      suggestedState.lang === answerLang &&
      suggestedState.chips.length > 0
      ? suggestedState.chips
      : fallbackChips
    : [];

  return (
    <div className="card stack">
      <div className="row-between">
        <div>
          <h3 style={{ margin: "0 0 2px" }}>Ask Questions About This File</h3>
          <p className="muted" style={{ margin: 0 }}>
            Get answers grounded in <strong>{shownFileLabel}</strong> in English,
            Hindi, or Kannada.
          </p>
        </div>

        <div className="row">
          {LANG_OPTIONS.map((opt) => (
            <button
              key={opt.code}
              type="button"
              onClick={() =>
                setLangOverride({ base: defaultLanguage, chosen: opt.code })
              }
              className={`btn btn-sm ${
                answerLang === opt.code ? "btn-primary" : ""
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {chipsToShow.length > 0 && (
        <div className="row" style={{ gap: "6px" }}>
          {chipsToShow.map((chip) => (
            <button
              key={chip}
              type="button"
              disabled={asking || !syllabusFile}
              onClick={() => submitQuestion(chip)}
              className="btn btn-sm"
              style={{
                borderRadius: "999px",
                background: "var(--primary-soft)",
                borderColor: "#c7d2fe",
                color: "var(--primary)",
                fontWeight: 500,
              }}
            >
              {chip}
            </button>
          ))}
        </div>
      )}

      {askError && <div className="alert alert-error">{askError}</div>}

      <form onSubmit={handleAsk} className="stack" style={{ gap: "10px" }}>
        <textarea
          rows={2}
          value={questionText}
          onChange={(e) => setQuestionText(e.target.value)}
          placeholder={`Ask a follow-up or doubt from ${shownFileLabel}...`}
          className="textarea"
          disabled={asking || !syllabusFile}
        />
        <div className="row-between">
          <span className="muted">
            Answer language:{" "}
            <strong>
              {LANG_OPTIONS.find((l) => l.code === answerLang)?.label}
            </strong>
          </span>
          <div className="row" style={{ gap: "8px", alignItems: "flex-start" }}>
            <VoiceInputButton
              language={answerLang}
              studentId={studentId}
              disabled={asking || !syllabusFile}
              onTranscript={(spoken) =>
                setQuestionText((prev) =>
                  prev.trim() ? `${prev.trim()} ${spoken}` : spoken
                )
              }
            />
            <button
              type="submit"
              disabled={asking || !syllabusFile || questionText.trim().length < 2}
              className="btn btn-primary"
            >
              {asking ? "Generating Answer..." : "Ask AI Tutor"}
            </button>
          </div>
        </div>
      </form>

      {fileHistory.length > 0 && (
        <div className="stack" style={{ gap: "12px" }}>
          {fileHistory.map((entry) => (
            <div key={entry.id} className="tutor-box stack" style={{ gap: "8px" }}>
              <div className="row-between">
                <strong style={{ fontSize: "0.85rem" }}>
                  Q: {entry.question}
                </strong>
                <span className="pill" style={{ background: "#fff" }}>
                  {entry.citation}
                </span>
              </div>
              <p
                style={{
                  margin: 0,
                  fontSize: "0.92rem",
                  lineHeight: 1.55,
                  whiteSpace: "pre-line",
                }}
              >
                {entry.answer}
              </p>
              {entry.visualSpec && (
                <InteractiveVisual
                  spec={entry.visualSpec}
                  language={entry.language}
                />
              )}
              <div className="row-between">
                <VoiceListenButton
                  text={entry.answer}
                  language={entry.language}
                  studentId={studentId}
                />
                <div className="muted" style={{ fontSize: "0.72rem" }}>
                  Language: {entry.language.toUpperCase()} • Route: {entry.route} (
                  {entry.latencyMs} ms)
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
