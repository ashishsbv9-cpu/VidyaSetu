import { useCallback, useEffect, useState } from "react";
import { api, getStoredToken } from "../api";
import { FileQnaBox } from "../components/FileQnaBox";
import { InteractiveVisual } from "../components/InteractiveVisual";
import { SubjectJoinPanel } from "../components/SubjectJoinPanel";
import { VoiceListenButton } from "../components/VoiceControls";
import {
  triggerCorrectAnswerVfx,
  triggerVictoryShower,
  triggerWrongAnswerVfx,
} from "../utils/sakugaVfx";
import type {
  AnswerResponse,
  AuthUser,
  ClassroomFileItem,
  ClassroomInfo,
  Language,
  Question,
  StudentResult,
  TutorResponse,
} from "../types";

interface StudentPageProps {
  user: AuthUser;
}

interface ApprovedWorksheetItem {
  id: number;
  topic: string;
  items_json: string;
  status: string;
}

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

export function StudentPage({ user }: StudentPageProps) {
  const [activeClassroom, setActiveClassroom] = useState<ClassroomInfo | null>(
    null
  );
  const [selectedFile, setSelectedFile] = useState<string>("");
  const [selectedDisplayName, setSelectedDisplayName] = useState<string>("");
  const [sessionActive, setSessionActive] = useState(false);
  const [language, setLanguage] = useState<Language>(user.language || "en");

  const [phase, setPhase] = useState<"pre" | "adaptive" | "post" | "done">(
    "pre"
  );
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [qIndex, setQIndex] = useState(0);
  const [adaptiveQuestion, setAdaptiveQuestion] = useState<Question | null>(
    null
  );
  const [adaptiveWhy, setAdaptiveWhy] = useState<string>("");

  const [lastAnswer, setLastAnswer] = useState<AnswerResponse | null>(null);
  const [chosenOptionIdx, setChosenOptionIdx] = useState<number | null>(null);
  const [tutor, setTutor] = useState<TutorResponse | null>(null);
  const [result, setResult] = useState<StudentResult | null>(null);
  const [classroomWorksheets, setClassroomWorksheets] = useState<
    ApprovedWorksheetItem[]
  >([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const loadApprovedWorksheets = useCallback(
    async (joinCode: string) => {
      try {
        const token = getStoredToken();
        const headers: HeadersInit = token
          ? { Authorization: `Bearer ${token}` }
          : {};
        const res = await fetch(
          `${API_BASE}/api/classrooms/${encodeURIComponent(
            joinCode
          )}/materials?student_id=${encodeURIComponent(user.id)}&strict=true`,
          { headers }
        );
        if (!res.ok) return;
        const data = (await res.json()) as {
          worksheets?: ApprovedWorksheetItem[];
        };
        setClassroomWorksheets(data.worksheets || []);
      } catch {
        // non-blocking
      }
    },
    [user.id]
  );

  useEffect(() => {
    if (!sessionActive || !activeClassroom?.join_code) return;
    const code = activeClassroom.join_code;
    let active = true;
    const syncWorksheets = async () => {
      if (active) {
        await loadApprovedWorksheets(code);
      }
    };
    syncWorksheets();
    window.addEventListener("focus", syncWorksheets);
    return () => {
      active = false;
      window.removeEventListener("focus", syncWorksheets);
    };
  }, [sessionActive, activeClassroom?.join_code, phase, loadApprovedWorksheets]);

  const startPhase = async (
    targetPhase: "pre" | "post",
    lang: Language,
    syllabusFilename: string,
    classroomId: string
  ) => {
    setLoading(true);
    setError("");
    setLastAnswer(null);
    setChosenOptionIdx(null);
    setTutor(null);
    try {
      const data = await api.startSession(
        user.id,
        targetPhase,
        lang,
        syllabusFilename,
        classroomId
      );
      if (data.questions.length === 0) {
        if (targetPhase === "post") {
          const finalRes = await api.getResult(
            user.id,
            syllabusFilename || undefined,
            classroomId
          );
          setResult(finalRes);
          setPhase("done");
          triggerVictoryShower(window.innerWidth / 2, window.innerHeight * 0.36);
          return;
        }
        const postData = await api.startSession(
          user.id,
          "post",
          lang,
          syllabusFilename,
          classroomId
        );
        setSessionId(postData.session_id);
        setQuestions(postData.questions);
        setQIndex(0);
        setPhase("post");
        return;
      }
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

  const handleStartClassroomPractice = (
    classroom: ClassroomInfo,
    fileItem: ClassroomFileItem
  ) => {
    setActiveClassroom(classroom);
    setSelectedFile(fileItem.syllabus_file);
    setSelectedDisplayName(fileItem.display_filename);
    setSessionActive(true);
    setResult(null);
    startPhase("pre", language, fileItem.syllabus_file, classroom.id);
  };

  const handleLanguageChange = (lang: Language) => {
    setLanguage(lang);
    if (
      sessionActive &&
      activeClassroom &&
      selectedFile &&
      (phase === "pre" || phase === "post")
    ) {
      startPhase(phase, lang, selectedFile, activeClassroom.id);
    }
  };

  const handleOptionClick = async (
    optionIdx: number,
    btnEl: HTMLButtonElement | null
  ) => {
    if (!sessionActive || sessionId === null || lastAnswer !== null) return;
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
      if (ans.diagnosis.correct) {
        triggerCorrectAnswerVfx(btnEl);
      } else {
        triggerWrongAnswerVfx(btnEl);
      }

      if (!ans.diagnosis.correct && ans.diagnosis.misconception_id) {
        const exp = await api.explainMisconception(
          user.id,
          currentQ.id,
          ans.diagnosis.misconception_id,
          language,
          selectedFile || undefined,
          {
            source_filename: selectedFile || undefined,
            classroom_id: activeClassroom?.id,
            chosen_option_index: optionIdx,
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

  const handleShowCorrectVisual = async () => {
    if (!sessionActive || sessionId === null || !lastAnswer?.diagnosis.correct) {
      return;
    }
    const currentQ = phase === "adaptive" ? adaptiveQuestion : questions[qIndex];
    if (!currentQ) return;
    setLoading(true);
    setError("");
    try {
      const promptMsg =
        language === "hi"
          ? "यह उत्तर सही क्यों है? इंटरैक्टिव दृश्य और चरण दिखाएँ"
          : language === "kn"
          ? "ಈ ಉತ್ತರ ಏಕೆ ಸರಿಯಾಗಿದೆ? ಸಂವಾದಾತ್ಮಕ ದೃಶ್ಯ ಮತ್ತು ಹಂತಗಳನ್ನು ತೋರಿಸಿ"
          : "Why does this answer work? Show an interactive visual proof.";
      const fu = await api.askTutorFollowup({
        student_id: user.id,
        session_id: sessionId,
        question_id: currentQ.id,
        user_message: promptMsg,
        chosen_option_index: chosenOptionIdx,
        misconception_id: null,
        language,
        source_filename: selectedFile || undefined,
        classroom_id: activeClassroom?.id,
        history: [],
      });
      setTutor({
        explanation: fu.reply,
        citation: fu.citation,
        chunk_id: null,
        route: fu.route,
        latency_ms: fu.latency_ms,
        cache_hit: false,
        visual_spec: fu.visual_spec,
      });
    } catch (e: unknown) {
      setError(
        e instanceof Error ? e.message : "Failed to load visual explanation"
      );
    } finally {
      setLoading(false);
    }
  };

  const handleContinue = async () => {
    if (!sessionActive || !activeClassroom) return;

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
        await startPhase("post", language, selectedFile, activeClassroom.id);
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
        await startPhase("post", language, selectedFile, activeClassroom.id);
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
            user.id,
            selectedFile || undefined,
            activeClassroom.id
          );
          setResult(finalRes);
          setPhase("done");
          triggerVictoryShower(window.innerWidth / 2, window.innerHeight * 0.36);
        } catch (e: unknown) {
          setError(e instanceof Error ? e.message : "Failed to load results");
        } finally {
          setLoading(false);
        }
      }
    }
  };

  const handleExitSession = () => {
    setSessionActive(false);
    setAdaptiveQuestion(null);
    setAdaptiveWhy("");
    setLastAnswer(null);
    setChosenOptionIdx(null);
    setTutor(null);
    setResult(null);
    setClassroomWorksheets([]);
  };

  if (!sessionActive || !activeClassroom) {
    return (
      <div className="container stack">
        <div className="row-between">
          <div>
            <h1 style={{ margin: "0 0 6px" }}>
              {user.avatar} Welcome, {user.display_name}
            </h1>
            <p className="muted" style={{ margin: 0 }}>
              Join a classroom with your teacher&apos;s code and enter any
              classroom to select its private study materials and start
              practice.
            </p>
          </div>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <SubjectJoinPanel
          studentId={user.id}
          language={language}
          onChangeLanguage={setLanguage}
          activeClassroom={activeClassroom}
          onSelectClassroom={setActiveClassroom}
          selectedFileKey={selectedFile}
          onSelectFileKey={setSelectedFile}
          onStartClassroomPractice={handleStartClassroomPractice}
        />
      </div>
    );
  }

  const activeQuestion =
    phase === "adaptive" ? adaptiveQuestion : questions[qIndex];
  const shownFileLabel = selectedDisplayName || selectedFile;

  return (
    <div className="container stack">
      {/* Top Bar */}
      <div className="card row-between">
        <div className="row">
          <span style={{ fontSize: "1.8rem" }}>{user.avatar}</span>
          <div>
            <strong>{user.display_name}</strong>
            <div className="muted" style={{ textTransform: "uppercase" }}>
              Phase: {phase}
              {phase !== "adaptive" && phase !== "done" && questions.length > 0
                ? ` • Q ${qIndex + 1}/${questions.length}`
                : ""}
            </div>
          </div>
          <span className="pill">
            [{activeClassroom.join_code}] {activeClassroom.subject_name}
          </span>
          {shownFileLabel && (
            <span className="pill">File: {shownFileLabel}</span>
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
            Back to {activeClassroom.subject_name}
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
          <div className="muted">
            Class: {activeClassroom.subject_name} • Source File:{" "}
            {shownFileLabel}
          </div>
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
              startPhase("pre", language, selectedFile, activeClassroom.id)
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
            Loading questions from {shownFileLabel}...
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
            {activeQuestion.options.map((opt, idx) => {
              const isChosen = chosenOptionIdx === idx;
              const verdictClass =
                isChosen && lastAnswer
                  ? lastAnswer.diagnosis.correct
                    ? "is-correct"
                    : "is-wrong"
                  : "";
              return (
                <button
                  key={idx}
                  disabled={loading || lastAnswer !== null}
                  onClick={(e) => handleOptionClick(idx, e.currentTarget)}
                  className={`option-btn ${verdictClass}`}
                  style={
                    isChosen && !lastAnswer
                      ? {
                          borderColor: "var(--ink)",
                          background: "var(--primary-soft)",
                        }
                      : undefined
                  }
                >
                  {opt}
                  {isChosen && lastAnswer
                    ? lastAnswer.diagnosis.correct
                      ? " ✓"
                      : " ✗"
                    : ""}
                </button>
              );
            })}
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

          {lastAnswer.diagnosis.correct && !tutor && (
            <div>
              <button
                type="button"
                onClick={handleShowCorrectVisual}
                disabled={loading}
                className="btn btn-sm"
                style={{ background: "var(--yellow-soft)" }}
              >
                {language === "hi"
                  ? "🔍 इंटरैक्टिव दृश्य प्रमाण देखें"
                  : language === "kn"
                  ? "🔍 ಸಂವಾದಾತ್ಮಕ ದೃಶ್ಯ ಪುರಾವೆ ನೋಡಿ"
                  : "🔍 Why does this work? (Interactive Visual)"}
              </button>
            </div>
          )}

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
                  studentId={user.id}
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

      {classroomWorksheets.length > 0 && (
        <div className="card stack" style={{ gap: "10px" }}>
          <div className="row-between">
            <div>
              <strong style={{ fontSize: "0.95rem" }}>
                📝 Approved Classroom Worksheets ({classroomWorksheets.length})
              </strong>
              <div className="muted">
                Released by your teacher for [{activeClassroom.join_code}]{" "}
                {activeClassroom.subject_name}
              </div>
            </div>
            <button
              type="button"
              onClick={() => loadApprovedWorksheets(activeClassroom.join_code)}
              className="btn btn-sm"
            >
              Refresh Worksheets
            </button>
          </div>
          {classroomWorksheets.map((ws) => {
            let body = ws.items_json;
            try {
              body =
                (JSON.parse(ws.items_json) as { draft?: string }).draft ||
                ws.items_json;
            } catch {
              // keep raw
            }
            return (
              <div
                key={ws.id}
                className="queue-item worksheet stack"
                style={{ gap: "6px" }}
              >
                <div className="row-between">
                  <strong>{ws.topic}</strong>
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="btn btn-sm"
                  >
                    Print Worksheet
                  </button>
                </div>
                <pre
                  style={{
                    margin: 0,
                    whiteSpace: "pre-wrap",
                    fontFamily: "inherit",
                    fontSize: "0.84rem",
                    lineHeight: 1.45,
                  }}
                >
                  {body}
                </pre>
              </div>
            );
          })}
        </div>
      )}

      {selectedFile && (
        <FileQnaBox
          syllabusFile={selectedFile}
          displayFilename={shownFileLabel}
          classroomId={activeClassroom.id}
          studentId={user.id}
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
