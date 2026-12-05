import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { SyllabusFile, TeacherQuestion } from "../types";

interface TeacherQuestionManagerProps {
  fileItem: SyllabusFile;
  onQuestionsChanged: () => void;
}

export function TeacherQuestionManager({
  fileItem,
  onQuestionsChanged,
}: TeacherQuestionManagerProps) {
  const [questions, setQuestions] = useState<TeacherQuestion[]>([]);
  const [chapters, setChapters] = useState<string[]>([]);
  const [selectedChapter, setSelectedChapter] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  // Post-upload question generation count (1-25)
  const [targetCount, setTargetCount] = useState<number>(6);

  // Add new question form state
  const [showAdd, setShowAdd] = useState(false);
  const [newPhase, setNewPhase] = useState<"pre" | "post">("pre");
  const [newTier, setNewTier] = useState<"Easy" | "Medium" | "Hard">("Medium");
  const [newPrompt, setNewPrompt] = useState("");
  const [newOptions, setNewOptions] = useState<string[]>(["", "", "", ""]);
  const [newCorrectIdx, setNewCorrectIdx] = useState<number>(0);

  // Edit existing question state
  const [editingQId, setEditingQId] = useState<number | null>(null);
  const [editPhase, setEditPhase] = useState<"pre" | "post">("pre");
  const [editTier, setEditTier] = useState<"Easy" | "Medium" | "Hard">("Easy");
  const [editPrompt, setEditPrompt] = useState("");
  const [editOptions, setEditOptions] = useState<string[]>(["", "", "", ""]);
  const [editCorrectIdx, setEditCorrectIdx] = useState<number>(0);

  const loadQuestions = useCallback(async () => {
    setLoading(true);
    setErr("");
    try {
      const res = await api.getTeacherQuestions(
        fileItem.filename,
        fileItem.classroom_id || undefined
      );
      setQuestions(res.questions || []);
      setChapters(res.chapters || []);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to load questions");
    } finally {
      setLoading(false);
    }
  }, [fileItem.filename, fileItem.classroom_id]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await api.getTeacherQuestions(
          fileItem.filename,
          fileItem.classroom_id || undefined
        );
        if (!active) return;
        setQuestions(res.questions || []);
        setChapters(res.chapters || []);
      } catch (e: unknown) {
        if (!active) return;
        setErr(e instanceof Error ? e.message : "Failed to load questions");
      }
    })();
    return () => {
      active = false;
    };
  }, [fileItem.filename, fileItem.classroom_id]);

  const handleRegenerateCount = async () => {
    const cleanN = Math.max(1, Math.min(25, Math.round(targetCount || 6)));
    setBusy(true);
    setMsg("");
    setErr("");
    try {
      const res = await api.regenerateQuestions(
        fileItem.filename,
        cleanN,
        fileItem.classroom_id || undefined,
        fileItem.topic,
        selectedChapter || undefined
      );
      const scopeLabel = selectedChapter
        ? ` (${selectedChapter})`
        : chapters.length > 1
        ? " across chapters"
        : "";
      setMsg(
        `Generated ${res.questions_created} concept questions${scopeLabel} for "${
          res.display_filename || fileItem.filename
        }" via ${res.route}. Review or edit any question below, or keep them as generated.`
      );
      await loadQuestions();
      onQuestionsChanged();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to generate questions");
    } finally {
      setBusy(false);
    }
  };

  const handleCreateQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanedOpts = newOptions.map((o) => o.trim());
    if (!newPrompt.trim() || cleanedOpts.filter(Boolean).length < 2) {
      setErr("Please enter a question prompt and at least 2 options.");
      return;
    }
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      await api.createTeacherQuestion({
        syllabus_file: fileItem.filename,
        classroom_id: fileItem.classroom_id || undefined,
        phase: newPhase,
        tier: newTier,
        text_en: newPrompt.trim(),
        options: cleanedOpts,
        correct_index: newCorrectIdx,
      });
      setNewPrompt("");
      setNewOptions(["", "", "", ""]);
      setNewCorrectIdx(0);
      setShowAdd(false);
      setMsg("New question added and visible to students in this classroom.");
      await loadQuestions();
      onQuestionsChanged();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to add question");
    } finally {
      setBusy(false);
    }
  };

  const beginEdit = (q: TeacherQuestion) => {
    setEditingQId(q.id);
    setEditPhase(q.phase);
    setEditTier(q.tier);
    setEditPrompt(q.text_en);
    const padded = [...q.options];
    while (padded.length < 4) padded.push("");
    setEditOptions(padded.slice(0, 4));
    setEditCorrectIdx(q.correct_index);
    setErr("");
    setMsg("");
  };

  const handleSaveEdit = async (questionId: number) => {
    const cleanedOpts = editOptions.map((o) => o.trim());
    if (!editPrompt.trim() || cleanedOpts.filter(Boolean).length < 2) {
      setErr("Question prompt and at least 2 options are required.");
      return;
    }
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      await api.updateTeacherQuestion(questionId, {
        classroom_id: fileItem.classroom_id || undefined,
        phase: editPhase,
        tier: editTier,
        text_en: editPrompt.trim(),
        options: cleanedOpts,
        correct_index: editCorrectIdx,
      });
      setEditingQId(null);
      setMsg(`Updated Question #${questionId}.`);
      await loadQuestions();
      onQuestionsChanged();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to update question");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (questionId: number) => {
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      await api.deleteTeacherQuestion(
        questionId,
        fileItem.classroom_id || undefined
      );
      setMsg(`Removed Question #${questionId}.`);
      await loadQuestions();
      onQuestionsChanged();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to delete question");
    } finally {
      setBusy(false);
    }
  };

  const shownName = fileItem.display_filename || fileItem.filename;

  return (
    <div className="card stack" style={{ gap: "14px" }}>
      <div className="row-between">
        <div>
          <h3 style={{ margin: "0 0 2px" }}>
            Classroom Questions Students Will Face — {shownName}
          </h3>
          <p className="muted" style={{ margin: 0 }}>
            {fileItem.join_code ? `[${fileItem.join_code}] ${fileItem.subject_name} • ` : ""}
            Generate 1–25 concept questions after upload, review existing items,
            or add/edit questions directly.
          </p>
        </div>

        <div className="row" style={{ gap: "8px" }}>
          <button
            type="button"
            disabled={busy}
            onClick={() => setShowAdd((v) => !v)}
            className="btn btn-sm btn-primary"
          >
            {showAdd ? "Close Add Form" : "+ Add Question"}
          </button>
          <button
            type="button"
            disabled={loading || busy}
            onClick={loadQuestions}
            className="btn btn-sm"
          >
            Refresh
          </button>
        </div>
      </div>

      {/* Post-Upload Question Count Generator (1–25) */}
      <div
        className="row-between"
        style={{
          padding: "10px 12px",
          borderRadius: "10px",
          background: "#f8fafc",
          border: "1px solid var(--border)",
          gap: "10px",
          flexWrap: "wrap",
        }}
      >
        <div className="row" style={{ gap: "10px", alignItems: "center", flexWrap: "wrap" }}>
          <label
            htmlFor="post-upload-question-count"
            style={{ fontSize: "0.85rem", fontWeight: 600 }}
          >
            Question Count (1–25):
          </label>
          <input
            id="post-upload-question-count"
            type="number"
            min={1}
            max={25}
            value={targetCount}
            onChange={(e) => {
              const val = Number(e.target.value);
              if (!Number.isNaN(val)) {
                setTargetCount(Math.max(1, Math.min(25, Math.round(val))));
              }
            }}
            className="input"
            style={{ width: "84px" }}
          />
          {chapters.length > 0 && (
            <select
              value={selectedChapter}
              onChange={(e) => setSelectedChapter(e.target.value)}
              className="select"
              style={{ maxWidth: "280px" }}
              title="Choose all chapters evenly or focus on a specific chapter"
            >
              <option value="">
                All Chapters / Sections ({chapters.length} detected)
              </option>
              {chapters.map((ch) => (
                <option key={ch} value={ch}>
                  {ch}
                </option>
              ))}
            </select>
          )}
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={handleRegenerateCount}
          className="btn btn-dark btn-sm"
        >
          {busy
            ? "Generating..."
            : `Generate ${targetCount} Concept Question${
                targetCount === 1 ? "" : "s"
              }`}
        </button>
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-info">{msg}</div>}

      {/* Add New Question Form */}
      {showAdd && (
        <form
          onSubmit={handleCreateQuestion}
          className="queue-item stack"
          style={{ gap: "10px" }}
        >
          <strong>Add Custom Question to {shownName}</strong>
          <div className="row" style={{ gap: "8px" }}>
            <select
              value={newPhase}
              onChange={(e) => setNewPhase(e.target.value as "pre" | "post")}
              className="select"
              style={{ width: "auto" }}
            >
              <option value="pre">Pre-Test</option>
              <option value="post">Post-Test</option>
            </select>
            <select
              value={newTier}
              onChange={(e) =>
                setNewTier(e.target.value as "Easy" | "Medium" | "Hard")
              }
              className="select"
              style={{ width: "auto" }}
            >
              <option value="Easy">Easy</option>
              <option value="Medium">Medium</option>
              <option value="Hard">Hard</option>
            </select>
          </div>
          <textarea
            rows={2}
            value={newPrompt}
            onChange={(e) => setNewPrompt(e.target.value)}
            className="textarea"
            placeholder="Enter question prompt..."
          />
          <div className="grid-2" style={{ gap: "8px" }}>
            {newOptions.map((opt, idx) => (
              <div key={idx} className="row" style={{ gap: "6px" }}>
                <input
                  type="radio"
                  name="new-correct-opt"
                  checked={newCorrectIdx === idx}
                  onChange={() => setNewCorrectIdx(idx)}
                  title="Mark as correct option"
                />
                <input
                  type="text"
                  value={opt}
                  onChange={(e) =>
                    setNewOptions((prev) =>
                      prev.map((v, i) => (i === idx ? e.target.value : v))
                    )
                  }
                  className="input"
                  placeholder={`Option ${String.fromCharCode(65 + idx)}${
                    newCorrectIdx === idx ? " (Correct)" : ""
                  }`}
                />
              </div>
            ))}
          </div>
          <div className="row-between">
            <span className="muted">
              Select the radio button next to the correct answer.
            </span>
            <button
              type="submit"
              disabled={busy}
              className="btn btn-primary btn-sm"
            >
              Save New Question
            </button>
          </div>
        </form>
      )}

      {/* Question List */}
      {loading ? (
        <span className="muted">Loading classroom questions...</span>
      ) : questions.length === 0 ? (
        <p className="muted" style={{ margin: 0 }}>
          No questions found for this file yet. Choose 1–25 above and click
          Generate Concept Questions or + Add Question.
        </p>
      ) : (
        <div className="stack" style={{ gap: "10px" }}>
          <span className="muted" style={{ fontWeight: 600 }}>
            Showing {questions.length} question
            {questions.length === 1 ? "" : "s"} students will see:
          </span>
          {questions.map((q, idx) => {
            const isEditing = editingQId === q.id;
            return (
              <div key={q.id} className="queue-item stack" style={{ gap: "8px" }}>
                {isEditing ? (
                  <>
                    <div className="row-between">
                      <strong>Editing Q{idx + 1}</strong>
                      <div className="row" style={{ gap: "6px" }}>
                        <select
                          value={editPhase}
                          onChange={(e) =>
                            setEditPhase(e.target.value as "pre" | "post")
                          }
                          className="select"
                          style={{ width: "auto" }}
                        >
                          <option value="pre">Pre-Test</option>
                          <option value="post">Post-Test</option>
                        </select>
                        <select
                          value={editTier}
                          onChange={(e) =>
                            setEditTier(
                              e.target.value as "Easy" | "Medium" | "Hard"
                            )
                          }
                          className="select"
                          style={{ width: "auto" }}
                        >
                          <option value="Easy">Easy</option>
                          <option value="Medium">Medium</option>
                          <option value="Hard">Hard</option>
                        </select>
                      </div>
                    </div>
                    <textarea
                      rows={2}
                      value={editPrompt}
                      onChange={(e) => setEditPrompt(e.target.value)}
                      className="textarea"
                    />
                    <div className="grid-2" style={{ gap: "8px" }}>
                      {editOptions.map((opt, optIdx) => (
                        <div key={optIdx} className="row" style={{ gap: "6px" }}>
                          <input
                            type="radio"
                            name={`edit-correct-${q.id}`}
                            checked={editCorrectIdx === optIdx}
                            onChange={() => setEditCorrectIdx(optIdx)}
                            title="Mark as correct option"
                          />
                          <input
                            type="text"
                            value={opt}
                            onChange={(e) =>
                              setEditOptions((prev) =>
                                prev.map((v, i) =>
                                  i === optIdx ? e.target.value : v
                                )
                              )
                            }
                            className="input"
                          />
                        </div>
                      ))}
                    </div>
                    <div className="row" style={{ gap: "8px" }}>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleSaveEdit(q.id)}
                        className="btn btn-success btn-sm"
                      >
                        Save Changes
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => setEditingQId(null)}
                        className="btn btn-sm"
                      >
                        Cancel
                      </button>
                    </div>
                  </>
                ) : (
                  <>
                    <div className="row-between">
                      <div className="row" style={{ gap: "6px", flexWrap: "wrap" }}>
                        <strong>Q{idx + 1}</strong>
                        <span className="pill" style={{ textTransform: "uppercase" }}>
                          {q.phase}
                        </span>
                        <span className="badge-tier">{q.tier}</span>
                        {q.concept_id && (
                          <span className="pill" style={{ background: "#FEF9C3" }}>
                            {q.concept_id}
                          </span>
                        )}
                      </div>
                      <div className="row" style={{ gap: "6px" }}>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => beginEdit(q)}
                          className="btn btn-sm"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleDelete(q.id)}
                          className="btn btn-danger btn-sm"
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                    <div style={{ fontWeight: 600, fontSize: "0.94rem" }}>
                      {q.text_en}
                    </div>
                    {(q.text_hi && q.text_hi !== q.text_en) || q.text_kn ? (
                      <div className="muted" style={{ fontSize: "0.78rem" }}>
                        {q.text_hi && q.text_hi !== q.text_en
                          ? `HI: ${q.text_hi}`
                          : ""}
                        {q.text_hi && q.text_hi !== q.text_en && q.text_kn
                          ? " • "
                          : ""}
                        {q.text_kn ? `KN: ${q.text_kn}` : ""}
                      </div>
                    ) : null}
                    <div className="grid-2" style={{ gap: "6px" }}>
                      {q.options.map((opt, optIdx) => {
                        const isAns = optIdx === q.correct_index;
                        return (
                          <div
                            key={optIdx}
                            style={{
                              padding: "6px 10px",
                              borderRadius: "8px",
                              fontSize: "0.82rem",
                              border: `1px solid ${
                                isAns ? "#16a34a" : "var(--border)"
                              }`,
                              background: isAns ? "#f0fdf4" : "#ffffff",
                              fontWeight: isAns ? 600 : 400,
                            }}
                          >
                            {String.fromCharCode(65 + optIdx)}. {opt}
                            {isAns ? " ✓" : ""}
                          </div>
                        );
                      })}
                    </div>
                  </>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
