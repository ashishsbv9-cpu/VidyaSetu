import { useEffect, useState } from "react";
import { api } from "../api";
import { FileQnaBox } from "../components/FileQnaBox";
import { InteractiveVisual } from "../components/InteractiveVisual";
import { VoiceListenButton } from "../components/VoiceControls";
import type {
  AnswerResponse,
  Language,
  Question,
  Student,
  StudentResult,
  SyllabusFile,
  TutorResponse,
} from "../types";

export function StudentPage() {
  const [students, setStudents] = useState<Student[]>([]);
  const [syllabi, setSyllabi] = useState<SyllabusFile[]>([]);
  const [selectedFile, setSelectedFile] = useState<string>("");
  const [selectedStudent, setSelectedStudent] = useState<Student | null>(null);
  const [language, setLanguage] = useState<Language>("en");

  const [phase, setPhase] = useState<"pre" | "adaptive" | "post" | "done">("pre");
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [qIndex, setQIndex] = useState(0);
  const [adaptiveQuestion, setAdaptiveQuestion] = useState<Question | null>(null);
  const [adaptiveWhy, setAdaptiveWhy] = useState<string>("");

  const [lastAnswer, setLastAnswer] = useState<AnswerResponse | null>(null);
  const [chosenOptionIdx, setChosenOptionIdx] = useState<number | null>(null);
  const [tutor, setTutor] = useState<TutorResponse | null>(null);
  const [result, setResult] = useState<StudentResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const loadLobby = async () => {
    try {
      const [studRes, sylRes] = await Promise.all([
        api.getStudents(),
        api.getSyllabi(),
      ]);
      setStudents(studRes.students);
      setSyllabi(sylRes.syllabi);
      setSelectedFile((prev) => {
        if (prev && sylRes.syllabi.some((s) => s.filename === prev)) {
          return prev;
        }
        return sylRes.syllabi[0]?.filename || "";
      });
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load student setup");
    }
  };

  useEffect(() => {
    loadLobby();
  }, []);

  const startPhase = async (
    student: Student,
    targetPhase: "pre" | "post",
    lang: Language,
    syllabusFilename: string
  ) => {
    setLoading(true);
    setError("");
    setLastAnswer(null);
    setChosenOptionIdx(null);
    setTutor(null);
    try {
      const data = await api.startSession(
        student.id,
        targetPhase,
        lang,
        syllabusFilename || undefined
      );
      setSessionId(data.session_id);
      setQuestions(data.questions);
      setQIndex(0);
      setPhase(targetPhase);
      if (data.syllabus_file) {
        setSelectedFile(data.syllabus_file);
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to start session");
    } finally {
      setLoading(false);
    }
  };

  const handleSelectStudent = (s: Student) => {
    if (!selectedFile) {
      setError("Please select a teacher-uploaded .txt file first.");
      return;
    }
    setSelectedStudent(s);
    setLanguage(s.language);
    setResult(null);
    startPhase(s, "pre", s.language, selectedFile);
  };

  const handleLanguageChange = (lang: Language) => {
    setLanguage(lang);
    if (selectedStudent && (phase === "pre" || phase === "post")) {
      startPhase(selectedStudent, phase, lang, selectedFile);
    }
  };

  const handleOptionClick = async (optionIdx: number) => {
    if (!selectedStudent || sessionId === null || lastAnswer !== null) return;
    const isAdaptive = phase === "adaptive";
    const currentQ = isAdaptive ? adaptiveQuestion : questions[qIndex];
    if (!currentQ) return;

    setLoading(true);
    setError("");
    setChosenOptionIdx(optionIdx);
    try {
      const ans = await api.submitAnswer(
        sessionId,
        currentQ.id,
        optionIdx,
        0,
        isAdaptive
      );
      setLastAnswer(ans);

      if (!ans.diagnosis.correct && ans.diagnosis.misconception_id) {
        const exp = await api.explainMisconception(
          selectedStudent.id,
          currentQ.id,
          ans.diagnosis.misconception_id,
          language,
          selectedFile || undefined,
          {
            source_filename: selectedFile || undefined,
            context_text: currentQ.prompt,
          }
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
        setAdaptiveQuestion(lastAnswer.next_item.question);
        setAdaptiveWhy(lastAnswer.next_item.why_this_question);
        setLastAnswer(null);
        setChosenOptionIdx(null);
        setTutor(null);
        setPhase("adaptive");
        return;
      }
      if (qIndex + 1 < questions.length) {
        setQIndex(qIndex + 1);
        setLastAnswer(null);
        setChosenOptionIdx(null);
        setTutor(null);
      } else {
        await startPhase(selectedStudent, "post", language, selectedFile);
      }
    } else if (phase === "adaptive") {
      setAdaptiveQuestion(null);
      setAdaptiveWhy("");
      if (qIndex + 1 < questions.length) {
        setQIndex(qIndex + 1);
        setLastAnswer(null);
        setChosenOptionIdx(null);
        setTutor(null);
        setPhase("pre");
      } else {
        await startPhase(selectedStudent, "post", language, selectedFile);
      }
    } else if (phase === "post") {
      if (qIndex + 1 < questions.length) {
        setQIndex(qIndex + 1);
        setLastAnswer(null);
        setChosenOptionIdx(null);
        setTutor(null);
      } else {
        setLoading(true);
        setError("");
        try {
          const finalRes = await api.getResult(
            selectedStudent.id,
            selectedFile || undefined
          );
          setResult(finalRes);
          setPhase("done");
        } catch (e: unknown) {
          setError(e instanceof Error ? e.message : "Failed to load results");
        } finally {
          setLoading(false);
        }
      }
    }
  };

  const handleExitSession = () => {
    setSelectedStudent(null);
    setAdaptiveQuestion(null);
    setAdaptiveWhy("");
    setLastAnswer(null);
    setChosenOptionIdx(null);
    setTutor(null);
    setResult(null);
    loadLobby();
  };

  if (!selectedStudent) {
    const chosenSyllabus = syllabi.find((s) => s.filename === selectedFile);
    return (
      <div className="container stack">
        <div className="row-between">
          <div>
            <h1 style={{ margin: "0 0 6px" }}>Select Study File & Student</h1>
            <p className="muted" style={{ margin: 0 }}>
              Choose the `.txt` file uploaded by your teacher, then pick your
              student profile to start questions generated from it.
            </p>
          </div>
          <button onClick={loadLobby} className="btn btn-sm">
            Refresh Files
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <div className="card stack" style={{ gap: "12px" }}>
          <div className="row-between">
            <strong style={{ fontSize: "0.95rem" }}>
              1. Select Teacher Syllabus File (.txt)
            </strong>
            {chosenSyllabus && (
              <span className="pill">
                {chosenSyllabus.question_count > 0
                  ? `${chosenSyllabus.question_count} questions ready`
                  : "Questions generate on start"}
              </span>
            )}
          </div>

          {syllabi.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>
              No syllabus files found yet. Ask your teacher to upload a `.txt`
              file in Teacher View.
            </p>
          ) : (
            <select
              value={selectedFile}
              onChange={(e) => setSelectedFile(e.target.value)}
              className="select"
            >
              {syllabi.map((item) => (
                <option key={item.id} value={item.filename}>
                  {item.filename} — {item.topic} (
                  {item.question_count > 0
                    ? `${item.question_count} Qs`
                    : "auto-generate"}
                  )
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="stack" style={{ gap: "10px" }}>
          <strong style={{ fontSize: "0.95rem" }}>
            2. Select Student Profile
          </strong>
          <div className="grid-4">
            {students.map((s) => (
              <button
                key={s.id}
                onClick={() => handleSelectStudent(s)}
                disabled={!selectedFile}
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
      </div>
    );
  }

  const activeQuestion =
    phase === "adaptive" ? adaptiveQuestion : questions[qIndex];
  const activeSyllabus = syllabi.find((s) => s.filename === selectedFile);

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
              {phase !== "adaptive" && phase !== "done" && questions.length > 0
                ? ` • Q ${qIndex + 1}/${questions.length}`
                : ""}
            </div>
          </div>
          {selectedFile && (
            <span className="pill" title={activeSyllabus?.topic || selectedFile}>
              File: {selectedFile}
            </span>
          )}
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
          <button
            onClick={() => handleLanguageChange("kn")}
            className={`btn btn-sm ${language === "kn" ? "btn-primary" : ""}`}
          >
            ಕನ್ನಡ
          </button>
          <button onClick={handleExitSession} className="link-btn">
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
              : language === "kn"
              ? "ಭೇಷ್! ನಿಮ್ಮ ಅಭ್ಯಾಸ ಪೂರ್ಣಗೊಂಡಿದೆ"
              : "Great work! Topic Loop Completed"}
          </h2>
          <div className="muted">Source File: {selectedFile}</div>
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
            onClick={() =>
              startPhase(selectedStudent, "pre", language, selectedFile)
            }
            className="btn btn-primary btn-full"
          >
            Practice Again
          </button>
        </div>
      )}

      {/* Active Question Card */}
      {phase !== "done" && loading && !activeQuestion && (
        <div className="card">
          <div style={{ color: "var(--primary)", fontSize: "0.9rem" }}>
            Loading questions from {selectedFile}...
          </div>
        </div>
      )}

      {phase !== "done" && activeQuestion && (
        <div className="card stack">
          <div className="row-between">
            <span className="badge-tier">Tier: {activeQuestion.tier}</span>
            {phase === "adaptive" && adaptiveWhy && (
              <span className="badge-why">
                Why this question? {adaptiveWhy}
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
                disabled={loading || lastAnswer !== null}
                onClick={() => handleOptionClick(idx)}
                className="option-btn"
                style={
                  chosenOptionIdx === idx
                    ? {
                        borderColor: "var(--primary)",
                        background: "var(--primary-soft)",
                      }
                    : undefined
                }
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
                  : language === "kn"
                  ? "ಸರಿಯಾದ ಉತ್ತರ!"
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
            <div className="tutor-box stack" style={{ gap: "10px" }}>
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
              {tutor.visual_spec && (
                <InteractiveVisual
                  spec={tutor.visual_spec}
                  language={language}
                />
              )}
              <div className="row-between">
                <VoiceListenButton
                  text={tutor.explanation}
                  language={language}
                  studentId={selectedStudent.id}
                />
                <div className="muted" style={{ fontSize: "0.72rem" }}>
                  Route: {tutor.route} ({tutor.latency_ms} ms)
                </div>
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

      {selectedFile && (
        <FileQnaBox
          syllabusFile={selectedFile}
          studentId={selectedStudent.id}
          defaultLanguage={language}
          activeQuiz={
            phase !== "done" && activeQuestion
              ? {
                  sessionId,
                  questionId: activeQuestion.id,
                  chosenOptionIndex: chosenOptionIdx,
                  misconceptionId:
                    lastAnswer?.diagnosis.misconception_id ?? null,
                  answered: lastAnswer !== null,
                  isCorrect: lastAnswer ? lastAnswer.diagnosis.correct : null,
                }
              : null
          }
        />
      )}
    </div>
  );
}