import { useState } from "react";
import { api } from "../api";
import { InteractiveVisual } from "./InteractiveVisual";
import type { AnswerLanguage, StudentAskResponse } from "../types";

interface QnaEntry {
  id: number;
  question: string;
  response: StudentAskResponse;
}

interface FileQnaBoxProps {
  syllabusFile: string;
  studentId?: string;
  defaultLanguage?: AnswerLanguage;
}

const LANG_OPTIONS: Array<{ code: AnswerLanguage; label: string }> = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिंदी (Hindi)" },
  { code: "kn", label: "ಕನ್ನಡ (Kannada)" },
];

export function FileQnaBox({
  syllabusFile,
  studentId = "student",
  defaultLanguage = "en",
}: FileQnaBoxProps) {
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

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = questionText.trim();
    if (!syllabusFile || trimmed.length < 2) return;

    setAsking(true);
    setAskError("");
    try {
      const res = await api.askFileQuestion(
        studentId,
        syllabusFile,
        trimmed,
        answerLang
      );
      setHistory((prev) => [
        { id: Date.now(), question: trimmed, response: res },
        ...prev,
      ]);
      setQuestionText("");
    } catch (err: unknown) {
      setAskError(
        err instanceof Error ? err.message : "Failed to get answer from file"
      );
    } finally {
      setAsking(false);
    }
  };

  const fileHistory = history.filter(
    (item) => item.response.syllabus_file === syllabusFile
  );

  return (
    <div className="card stack">
      <div className="row-between">
        <div>
          <h3 style={{ margin: "0 0 2px" }}>Ask Questions About This File</h3>
          <p className="muted" style={{ margin: 0 }}>
            Get answers grounded in <strong>{syllabusFile}</strong> in English,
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

      {askError && <div className="alert alert-error">{askError}</div>}

      <form onSubmit={handleAsk} className="stack" style={{ gap: "10px" }}>
        <textarea
          rows={2}
          value={questionText}
          onChange={(e) => setQuestionText(e.target.value)}
          placeholder={`Ask a doubt or question from ${syllabusFile}...`}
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
          <button
            type="submit"
            disabled={asking || !syllabusFile || questionText.trim().length < 2}
            className="btn btn-primary"
          >
            {asking ? "Generating Answer..." : "Ask AI Tutor"}
          </button>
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
                  {entry.response.citation}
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
                {entry.response.answer}
              </p>
              {entry.response.visual_spec && (
                <InteractiveVisual
                  spec={entry.response.visual_spec}
                  language={entry.response.language}
                />
              )}
              <div className="muted" style={{ fontSize: "0.72rem" }}>
                Language: {entry.response.language.toUpperCase()} • Route:{" "}
                {entry.response.route} ({entry.response.latency_ms} ms)
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
