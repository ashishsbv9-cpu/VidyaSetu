import { useEffect, useState } from "react";
import { api } from "../api";
import type {
  AnswerResponse,
  Language,
  Question,
  Student,
  StudentResult,
  TutorResponse,
} from "../types";

export function StudentPage() {
  const [students, setStudents] = useState<Student[]>([]);
  const [selectedStudent, setSelectedStudent] = useState<Student | null>(null);
  const [language, setLanguage] = useState<Language>("en");

  const [phase, setPhase] = useState<"pre" | "adaptive" | "post" | "done">("pre");
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [qIndex, setQIndex] = useState(0);

  const [lastAnswer, setLastAnswer] = useState<AnswerResponse | null>(null);
  const [tutor, setTutor] = useState<TutorResponse | null>(null);
  const [result, setResult] = useState<StudentResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .getStudents()
      .then((res) => setStudents(res.students))
      .catch((e) => setError(e.message));
  }, []);

  const startPhase = async (
    student: Student,
    targetPhase: "pre" | "post",
    lang: Language
  ) => {
    setLoading(true);
    setError("");
    setLastAnswer(null);
    setTutor(null);
    try {
      const data = await api.startSession(student.id, targetPhase, lang);
      setSessionId(data.session_id);
      setQuestions(data.questions);
      setQIndex(0);
      setPhase(targetPhase);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to start session");
    } finally {
      setLoading(false);
    }
  };

  const handleSelectStudent = (s: Student) => {
    setSelectedStudent(s);
    setLanguage(s.language);
    setResult(null);
    startPhase(s, "pre", s.language);
  };

  const handleLanguageChange = (lang: Language) => {
    setLanguage(lang);
    if (selectedStudent && (phase === "pre" || phase === "post")) {
      startPhase(selectedStudent, phase, lang);
    }
  };

  const handleOptionClick = async (optionIdx: number) => {
    if (!selectedStudent || sessionId === null) return;
    const currentQ =
      phase === "adaptive" && lastAnswer
        ? lastAnswer.next_item.question
        : questions[qIndex];
    if (!currentQ) return;

    setLoading(true);
    setError("");
    try {
      const ans = await api.submitAnswer(sessionId, currentQ.id, optionIdx, 0);
      setLastAnswer(ans);

      if (!ans.diagnosis.correct && ans.diagnosis.misconception_id) {
        const exp = await api.explainMisconception(
          selectedStudent.id,
          currentQ.id,
          ans.diagnosis.misconception_id,
          language
        );
        setTutor(exp);
      } else {
        setTutor(null);
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Error submitting answer");
    } finally {
      setLoading(false);
    }
  };

  const handleContinue = async () => {
    if (!selectedStudent) return;

    if (phase === "pre") {
      if (lastAnswer && !lastAnswer.diagnosis.correct) {
        setPhase("adaptive");
        return;
      }
      if (qIndex + 1 < questions.length) {
        setQIndex(qIndex + 1);
        setLastAnswer(null);
        setTutor(null);
      } else {
        await startPhase(selectedStudent, "post", language);
      }
    } else if (phase === "adaptive") {
      await startPhase(selectedStudent, "post", language);
    } else if (phase === "post") {
      if (qIndex + 1 < questions.length) {
        setQIndex(qIndex + 1);
        setLastAnswer(null);
        setTutor(null);
      } else {
        setLoading(true);
        try {
          const finalRes = await api.getResult(selectedStudent.id);
          setResult(finalRes);
          setPhase("done");
        } finally {
          setLoading(false);
        }
      }
    }
  };

  if (!selectedStudent) {
    return (
      <div className="container stack">
        <div>
          <h1 style={{ margin: "0 0 6px" }}>Select Student Session</h1>
          <p className="muted" style={{ margin: 0 }}>
            Choose a student profile to start the Class 6 Fractions adaptive loop.
          </p>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <div className="grid-4">
          {students.map((s) => (
            <button
              key={s.id}
              onClick={() => handleSelectStudent(s)}
              className="student-card"
            >
              <span style={{ fontSize: "2.2rem" }}>{s.avatar}</span>
              <strong>{s.display_name}</strong>
              <span className="pill" style={{ textTransform: "uppercase" }}>
                {s.language}
              </span>
            </button>
          ))}
        </div>
      </div>
    );
  }

  const activeQuestion =
    phase === "adaptive" && lastAnswer
      ? lastAnswer.next_item.question
      : questions[qIndex];

  return (
    <div className="container stack">
      {/* Top Bar */}
      <div className="card row-between">
        <div className="row">
          <span style={{ fontSize: "1.8rem" }}>{selectedStudent.avatar}</span>
          <div>
            <strong>{selectedStudent.display_name}</strong>
            <div className="muted" style={{ textTransform: "uppercase" }}>
              Phase: {phase}
            </div>
          </div>
        </div>

        <div className="row">
          <button
            onClick={() => handleLanguageChange("en")}
            className={`btn btn-sm ${language === "en" ? "btn-primary" : ""}`}
          >
            English
          </button>
          <button
            onClick={() => handleLanguageChange("hi")}
            className={`btn btn-sm ${language === "hi" ? "btn-primary" : ""}`}
          >
            हिंदी
          </button>
          <button onClick={() => setSelectedStudent(null)} className="link-btn">
            Exit Session
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {/* End Screen */}
      {phase === "done" && result && (
        <div className="card stack">
          <h2 style={{ margin: 0 }}>
            {language === "hi"
              ? "शाबाश! आपका अभ्यास पूरा हुआ"
              : "Great work! Topic Loop Completed"}
          </h2>
          <div className="grid-3">
            <div className="stat-box">
              <div className="muted">Pre-Test</div>
              <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>
                {result.pre_score}%
              </div>
            </div>
            <div className="stat-box indigo">
              <div style={{ fontSize: "0.75rem" }}>Post-Test</div>
              <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>
                {result.post_score}%
              </div>
            </div>
            <div className="stat-box green">
              <div style={{ fontSize: "0.75rem" }}>Mastery Gain</div>
              <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>
                {result.delta >= 0 ? `+${result.delta}` : result.delta}%
              </div>
            </div>
          </div>
          <button
            onClick={() => startPhase(selectedStudent, "pre", language)}
            className="btn btn-primary btn-full"
          >
            Practice Again
          </button>
        </div>
      )}

      {/* Active Question Card */}
      {phase !== "done" && activeQuestion && (
        <div className="card stack">
          <div className="row-between">
            <span className="badge-tier">Tier: {activeQuestion.tier}</span>
            {phase === "adaptive" && lastAnswer && (
              <span className="badge-why">
                Why this question? {lastAnswer.next_item.why_this_question}
              </span>
            )}
          </div>

          <h2 style={{ margin: 0, fontSize: "1.12rem" }}>
            {activeQuestion.prompt}
          </h2>

          <div className="stack" style={{ gap: "10px" }}>
            {activeQuestion.options.map((opt, idx) => (
              <button
                key={idx}
                disabled={loading}
                onClick={() => handleOptionClick(idx)}
                className="option-btn"
              >
                {opt}
              </button>
            ))}
          </div>

          {loading && (
            <div style={{ color: "var(--primary)", fontSize: "0.875rem" }}>
              Checking answer & preparing grounded feedback...
            </div>
          )}
        </div>
      )}

      {/* Diagnosis + Grounded Tutor Card */}
      {lastAnswer && phase !== "done" && (
        <div className="card stack">
          <div className="row-between">
            <strong
              style={{
                color: lastAnswer.diagnosis.correct
                  ? "var(--green)"
                  : "var(--red)",
              }}
            >
              {lastAnswer.diagnosis.correct
                ? language === "hi"
                  ? "सही उत्तर!"
                  : "Correct!"
                : `${lastAnswer.diagnosis.error_type} (${
                    lastAnswer.diagnosis.misconception_id || "Review"
                  })`}
            </strong>
            <span className="muted">
              Session Score: {lastAnswer.updated_score}%
            </span>
          </div>

          {tutor && (
            <div className="tutor-box stack" style={{ gap: "8px" }}>
              <div className="row-between">
                <strong style={{ fontSize: "0.75rem", color: "var(--amber)" }}>
                  VIDYASETU TUTOR
                </strong>
                <span className="pill" style={{ background: "#fff" }}>
                  {tutor.citation}
                </span>
              </div>
              <p
                style={{
                  margin: 0,
                  fontSize: "0.9rem",
                  lineHeight: 1.5,
                  whiteSpace: "pre-line",
                }}
              >
                {tutor.explanation}
              </p>
              <div className="muted" style={{ fontSize: "0.72rem" }}>
                Route: {tutor.route} ({tutor.latency_ms} ms)
              </div>
            </div>
          )}

          <button
            onClick={handleContinue}
            className="btn btn-primary btn-full"
          >
            {phase === "pre" && !lastAnswer.diagnosis.correct
              ? "Try Adaptive Practice Item →"
              : "Next →"}
          </button>
        </div>
      )}
    </div>
  );
}