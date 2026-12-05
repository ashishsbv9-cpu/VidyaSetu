import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { InteractiveVisual } from "../components/InteractiveVisual";
import { ClassroomMonitorPanel } from "../components/ClassroomMonitorPanel";
import { TeacherQuestionManager } from "../components/TeacherQuestionManager";
import type {
  AuditDecision,
  AuthUser,
  ClassroomInfo,
  Language,
  SyllabusFile,
  TeacherSummary,
} from "../types";

interface TeacherPageProps {
  user: AuthUser;
}

export function TeacherPage({ user }: TeacherPageProps) {
  const [summary, setSummary] = useState<TeacherSummary | null>(null);
  const [audit, setAudit] = useState<AuditDecision[]>([]);
  const [syllabi, setSyllabi] = useState<SyllabusFile[]>([]);
  const [classrooms, setClassrooms] = useState<ClassroomInfo[]>([]);
  const [selectedClassroomId, setSelectedClassroomId] = useState<string>("");
  const [showQuickCreate, setShowQuickCreate] = useState(false);
  const [newSubject, setNewSubject] = useState("");
  const [newClassTopic, setNewClassTopic] = useState("");
  const [newGrade, setNewGrade] = useState("");
  const [monitorRefresh, setMonitorRefresh] = useState(0);
  const [txtFile, setTxtFile] = useState<File | null>(null);
  const [topic, setTopic] = useState("");
  const [managedFileKey, setManagedFileKey] = useState<string>("");
  const [wsLang, setWsLang] = useState<Language>("en");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editedText, setEditedText] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [loading, setLoading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const loadSeqRef = useRef(0);

  const loadClassroomScope = useCallback(
    async (classroomId: string) => {
      const seq = ++loadSeqRef.current;
      try {
        const clsData = await api.getClassrooms({ teacher_id: user.id });
        if (seq !== loadSeqRef.current) return;

        setClassrooms(clsData.classrooms);
        const resolvedCid =
          classroomId && clsData.classrooms.some((c) => c.id === classroomId)
            ? classroomId
            : clsData.classrooms[0]?.id || "";

        if (resolvedCid !== classroomId) {
          setSelectedClassroomId(resolvedCid);
        }
        const resolvedCls = clsData.classrooms.find((c) => c.id === resolvedCid);
        if (resolvedCls && !classroomId) {
          setTopic((t) => t || `${resolvedCls.subject_name} - ${resolvedCls.topic}`);
        }

        if (!resolvedCid) {
          setSummary({
            class_summary: "Create a classroom to start tracking misconceptions and deltas.",
            misconception_chart: {},
            student_deltas: [],
            approval_queue: { explanations: [], worksheets: [] },
          });
          setAudit([]);
          setSyllabi([]);
          setManagedFileKey("");
          return;
        }

        const [sumData, auditData, syllabiData] = await Promise.all([
          api.getTeacherSummary({ teacher_id: user.id, classroom_id: resolvedCid }),
          api.getAudit({ teacher_id: user.id, classroom_id: resolvedCid }),
          api.getSyllabi({ teacher_id: user.id, classroom_id: resolvedCid }),
        ]);
        if (seq !== loadSeqRef.current) return;

        setSummary(sumData);
        setAudit(auditData.decisions);
        setSyllabi(syllabiData.syllabi);
        setManagedFileKey((prev) => {
          if (prev && syllabiData.syllabi.some((s) => s.filename === prev)) {
            return prev;
          }
          return syllabiData.syllabi[0]?.filename || "";
        });
      } catch (e: unknown) {
        if (seq !== loadSeqRef.current) return;
        setStatusMsg(
          e instanceof Error ? e.message : "Failed to load teacher data"
        );
      }
    },
    [user.id]
  );

  const loadData = useCallback(
    () => loadClassroomScope(selectedClassroomId),
    [loadClassroomScope, selectedClassroomId]
  );

  useEffect(() => {
    let active = true;
    (async () => {
      if (active) {
        await loadClassroomScope(selectedClassroomId);
      }
    })();
    return () => {
      active = false;
    };
  }, [loadClassroomScope, selectedClassroomId]);

  const handleQuickCreateClassroom = async () => {
    if (!newSubject.trim() || !newClassTopic.trim()) return;
    setLoading(true);
    setStatusMsg("");
    try {
      const created = await api.createClassroom({
        subject_name: newSubject.trim(),
        topic: newClassTopic.trim(),
        grade: newGrade.trim() || undefined,
        teacher_id: user.id,
        teacher_name: user.display_name,
      });
      setSelectedClassroomId(created.id);
      setManagedFileKey("");
      setTopic(`${created.subject_name} - ${created.topic}`);
      setNewSubject("");
      setNewClassTopic("");
      setNewGrade("");
      setShowQuickCreate(false);
      setMonitorRefresh((n) => n + 1);
      setStatusMsg(
        `Created classroom [${created.join_code}] ${created.subject_name} — ${created.topic}. Share join code "${created.join_code}" with your students.`
      );
      await loadClassroomScope(created.id);
    } catch (err: unknown) {
      setStatusMsg(
        err instanceof Error ? err.message : "Failed to create classroom"
      );
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!txtFile || !selectedClassroomId) return;
    setLoading(true);
    setStatusMsg("");
    try {
      const targetCls = classrooms.find((c) => c.id === selectedClassroomId);
      const effectiveTopic =
        topic.trim() ||
        (targetCls ? `${targetCls.subject_name} - ${targetCls.topic}` : "");
      const res = await api.uploadTxt(
        txtFile,
        effectiveTopic,
        selectedClassroomId
      );
      setManagedFileKey(res.filename);
      setStatusMsg(
        `Uploaded "${res.display_filename || res.filename}" into [${
          targetCls?.join_code || "class"
        }] ${targetCls?.subject_name || ""} (${res.chunks_created} chunks indexed, ${
          res.questions_created
        } questions generated via ${res.route}). Review or customize questions below.`
      );
      setTxtFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      await loadData();
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setLoading(false);
    }
  };

  const handleDraftWorksheet = async () => {
    setLoading(true);
    setStatusMsg("");
    try {
      const targetCls = classrooms.find((c) => c.id === selectedClassroomId);
      const effectiveTopic =
        topic.trim() ||
        (targetCls
          ? `${targetCls.subject_name} - ${targetCls.topic}`
          : "Class 6 Mathematics - Fractions");
      const res = await api.draftWorksheet(
        effectiveTopic,
        wsLang,
        undefined,
        selectedClassroomId || undefined
      );
      setStatusMsg(`Drafted worksheet #${res.worksheet_id} via ${res.route}.`);
      await loadData();
    } catch (err: unknown) {
      setStatusMsg(
        err instanceof Error ? err.message : "Failed to draft worksheet"
      );
    } finally {
      setLoading(false);
    }
  };

  const handleApproval = async (
    targetType: "explanation" | "worksheet",
    id: number,
    action: "approved" | "rejected" | "edited",
    customText?: string
  ) => {
    try {
      await api.approveItem(targetType, id, action, customText);
      setEditingId(null);
      setStatusMsg(`${targetType} #${id} marked as ${action}.`);
      await loadData();
    } catch (err: unknown) {
      setStatusMsg(
        err instanceof Error ? err.message : "Approval action failed"
      );
    }
  };

  return (
    <div className="container-wide stack">
      <div className="row-between">
        <div>
          <h1 style={{ margin: "0 0 4px" }}>
            {user.avatar} Teacher Control & Insights ({user.display_name})
          </h1>
          <p className="muted" style={{ margin: 0 }}>
            Upload a `.pdf` or `.txt` study file to create a private classroom
            question set, inspect class misconceptions, and approve AI outputs.
          </p>
        </div>
        <button onClick={loadData} className="btn">
          Refresh Dashboard
        </button>
      </div>

      {statusMsg && <div className="alert alert-info">{statusMsg}</div>}

      {/* Upload & Worksheet Generator */}
      <div className="grid-2">
        <form onSubmit={handleUpload} className="card stack">
          <div className="row-between">
            <h3 style={{ margin: 0 }}>1. Upload Study Material (PDF / TXT) to Classroom</h3>
            <button
              type="button"
              onClick={() => setShowQuickCreate((v) => !v)}
              className="btn btn-sm"
            >
              {showQuickCreate ? "Cancel" : "+ Create Classroom"}
            </button>
          </div>
          <p className="muted" style={{ margin: 0 }}>
            Upload a `.pdf` or `.txt` study file into the chosen classroom.
            Files are private to that classroom—only joined students can access
            them.
          </p>

          {showQuickCreate && (
            <div
              className="stack"
              style={{
                padding: "10px",
                borderRadius: "10px",
                background: "#f8fafc",
                border: "1px solid var(--border)",
                gap: "8px",
              }}
            >
              <strong style={{ fontSize: "0.82rem" }}>New Classroom</strong>
              <input
                type="text"
                value={newSubject}
                onChange={(e) => setNewSubject(e.target.value)}
                className="input"
                placeholder="Subject (e.g. OS, DSA, Mathematics)"
              />
              <input
                type="text"
                value={newClassTopic}
                onChange={(e) => setNewClassTopic(e.target.value)}
                className="input"
                placeholder="Topic (e.g. Multiprocessing, Queues)"
              />
              <input
                type="text"
                value={newGrade}
                onChange={(e) => setNewGrade(e.target.value)}
                className="input"
                placeholder="Grade / Semester (optional)"
              />
              <button
                type="button"
                disabled={loading || !newSubject.trim() || !newClassTopic.trim()}
                onClick={handleQuickCreateClassroom}
                className="btn btn-primary btn-sm"
              >
                Create Class & Get Join Code
              </button>
            </div>
          )}

          {classrooms.length === 0 ? (
            <div className="alert alert-info">
              Create a classroom first (click <strong>+ Create Classroom</strong>{" "}
              or use Classroom Monitor below) before uploading study files.
            </div>
          ) : (
            <div className="stack" style={{ gap: "4px" }}>
              <span className="muted" style={{ fontWeight: 600 }}>
                Target Classroom
              </span>
              <select
                value={selectedClassroomId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedClassroomId(id);
                  setManagedFileKey("");
                  const cls = classrooms.find((c) => c.id === id);
                  setTopic(cls ? `${cls.subject_name} - ${cls.topic}` : "");
                }}
                className="select"
              >
                {classrooms.map((cls) => (
                  <option key={cls.id} value={cls.id}>
                    [{cls.join_code}] {cls.subject_name} — {cls.topic}
                  </option>
                ))}
              </select>
            </div>
          )}

          <input
            type="text"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            className="input"
            placeholder="Material topic (optional)"
          />
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.txt"
            onChange={(e) => setTxtFile(e.target.files?.[0] || null)}
          />
          <button
            type="submit"
            disabled={!txtFile || !selectedClassroomId || loading}
            className="btn btn-primary"
          >
            {loading
              ? "Indexing & Generating Questions..."
              : "Upload to Selected Classroom"}
          </button>
        </form>

        <div className="card stack">
          <h3 style={{ margin: 0 }}>2. Draft Remedial Worksheet</h3>
          <p className="muted" style={{ margin: 0 }}>
            Generates 3 targeted practice questions for your selected classroom
            topic. Drafts stay pending in the Approval Gate below until you
            approve them for students to view &amp; print inside that classroom.
          </p>
          <div className="row">
            <select
              value={wsLang}
              onChange={(e) => setWsLang(e.target.value as Language)}
              className="select"
              style={{ width: "auto" }}
            >
              <option value="en">English</option>
              <option value="hi">Hindi (हिंदी)</option>
              <option value="kn">Kannada (ಕನ್ನಡ)</option>
            </select>
            <button
              onClick={handleDraftWorksheet}
              disabled={loading || !selectedClassroomId}
              className="btn btn-dark"
            >
              Generate Draft for Class
            </button>
          </div>
        </div>
      </div>

      {/* Uploaded Classroom Files (Private to Selected Targeted Classroom) */}
      {(() => {
        const targetCls = classrooms.find((c) => c.id === selectedClassroomId);
        const clsTag = targetCls
          ? `[${targetCls.join_code}] ${targetCls.subject_name}`
          : "";
        const activeManaged = syllabi.find((s) => s.filename === managedFileKey) || syllabi[0];
        return (
          <>
            <div className="card stack">
              <div className="row-between">
                <h3 style={{ margin: 0 }}>
                  Your Classroom Study Files (Private Per Class)
                </h3>
                {clsTag && <span className="pill">{clsTag}</span>}
              </div>
              {syllabi.length === 0 ? (
                <p className="muted" style={{ margin: 0 }}>
                  No study files uploaded in {clsTag || "this classroom"} yet.
                  Upload a `.pdf` or `.txt` file above.
                </p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Classroom</th>
                        <th>Filename</th>
                        <th>Topic</th>
                        <th>Chunks</th>
                        <th>Questions</th>
                        <th>Generation Route</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {syllabi.map((item) => (
                        <tr key={item.id}>
                          <td>
                            {item.join_code ? (
                              <span className="pill">
                                [{item.join_code}] {item.subject_name}
                              </span>
                            ) : (
                              <span className="muted">Unassigned</span>
                            )}
                          </td>
                          <td>
                            <strong>{item.display_filename || item.filename}</strong>
                          </td>
                          <td>{item.topic}</td>
                          <td>{item.chunk_count}</td>
                          <td>
                            {item.question_count > 0
                              ? `${item.question_count} ready`
                              : "Auto-generates on start"}
                          </td>
                          <td style={{ color: "var(--primary)" }}>{item.route}</td>
                          <td>
                            <button
                              type="button"
                              onClick={() => setManagedFileKey(item.filename)}
                              className={`btn btn-sm ${
                                (activeManaged?.filename || managedFileKey) === item.filename
                                  ? "btn-primary"
                                  : ""
                              }`}
                            >
                              {(activeManaged?.filename || managedFileKey) === item.filename
                                ? "Viewing Questions"
                                : "Manage Questions"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Post-Upload Question Generator (1-25) & View/Add/Edit Questions */}
            {activeManaged ? (
              <TeacherQuestionManager
                key={`${selectedClassroomId}:${activeManaged.filename}`}
                fileItem={activeManaged}
                onQuestionsChanged={loadData}
              />
            ) : targetCls ? (
              <div className="card">
                <p className="muted" style={{ margin: 0 }}>
                  No questions to inspect in <strong>{clsTag}</strong> yet — upload
                  a `.pdf` or `.txt` file into this classroom to view and manage its
                  questions.
                </p>
              </div>
            ) : null}
          </>
        );
      })()}

      {/* Summary & Deltas */}
      {summary && (
        <div className="grid-2">
          <div className="card stack">
            <div className="row-between">
              <h3 style={{ margin: 0 }}>Class Summary</h3>
              {(() => {
                const targetCls = classrooms.find((c) => c.id === selectedClassroomId);
                return targetCls ? (
                  <span className="pill">
                    [{targetCls.join_code}] {targetCls.subject_name}
                  </span>
                ) : null;
              })()}
            </div>
            <p
              style={{
                margin: 0,
                padding: "12px",
                background: "#f1f5f9",
                borderRadius: "10px",
                fontSize: "0.9rem",
              }}
            >
              {summary.class_summary}
            </p>
            <strong style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
              MISCONCEPTION FREQUENCY
            </strong>
            {Object.keys(summary.misconception_chart).length === 0 ? (
              <p className="muted" style={{ margin: 0 }}>
                No misconceptions logged yet.
              </p>
            ) : (
              <div className="stack" style={{ gap: "8px" }}>
                {Object.entries(summary.misconception_chart).map(
                  ([misc, count]) => (
                    <div key={misc} className="row">
                      <span style={{ width: "44px", fontWeight: 600 }}>
                        {misc}
                      </span>
                      <div className="bar-track">
                        <div
                          className="bar-fill"
                          style={{ width: `${Math.min(100, count * 20)}%` }}
                        />
                      </div>
                      <span className="muted">{count}</span>
                    </div>
                  )
                )}
              </div>
            )}
          </div>

          <div className="card stack">
            <div className="row-between">
              <h3 style={{ margin: 0 }}>Student Before / After Deltas</h3>
              {(() => {
                const targetCls = classrooms.find((c) => c.id === selectedClassroomId);
                return targetCls ? (
                  <span className="pill">
                    [{targetCls.join_code}] {targetCls.subject_name}
                  </span>
                ) : null;
              })()}
            </div>
            {summary.student_deltas.length === 0 ? (
              <p className="muted" style={{ margin: 0 }}>
                No students enrolled in this classroom yet. Students will appear
                here once they join with the class code and practice.
              </p>
            ) : (
              summary.student_deltas.map((st) => (
                <div
                  key={st.student_id}
                  className="row-between"
                  style={{
                    padding: "8px 0",
                    borderBottom: "1px solid var(--border)",
                  }}
                >
                  <strong>{st.name}</strong>
                  <div className="row" style={{ fontSize: "0.82rem" }}>
                    <span className="muted">Pre: {st.pre_score ?? "-"}%</span>
                    <span>Post: {st.post_score ?? "-"}%</span>
                    <span
                      className="pill"
                      style={{
                        background:
                          (st.delta ?? 0) > 0 ? "var(--green-soft)" : "#f1f5f9",
                        color: (st.delta ?? 0) > 0 ? "var(--green)" : "#475569",
                      }}
                    >
                      {st.delta !== null
                        ? `${st.delta >= 0 ? "+" : ""}${st.delta}%`
                        : "Pending"}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Teacher Approval Gate */}
      {summary && (
        <div className="card stack">
          <div className="row-between">
            <h3 style={{ margin: 0 }}>
              Teacher Approval Gate (Nothing reaches students without sign-off)
            </h3>
            {(() => {
              const targetCls = classrooms.find((c) => c.id === selectedClassroomId);
              return targetCls ? (
                <span className="pill">
                  [{targetCls.join_code}] {targetCls.subject_name}
                </span>
              ) : null;
            })()}
          </div>

          {summary.approval_queue.explanations.length === 0 &&
          summary.approval_queue.worksheets.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>
              Queue is clear.
            </p>
          ) : (
            <div className="stack">
              {summary.approval_queue.explanations.map((exp) => (
                <div key={`exp-${exp.id}`} className="queue-item">
                  <div className="row-between muted">
                    <span>
                      Explanation #{exp.id} • Student:{" "}
                      <strong>{exp.student_id}</strong> •{" "}
                      {exp.misconception_id} ({exp.language.toUpperCase()})
                    </span>
                    <span>{exp.citation}</span>
                  </div>

                  {editingId === exp.id ? (
                    <textarea
                      value={editedText}
                      onChange={(e) => setEditedText(e.target.value)}
                      rows={3}
                      className="textarea"
                    />
                  ) : (
                    <p style={{ margin: 0, fontSize: "0.9rem" }}>{exp.text}</p>
                  )}

                  {exp.visual_spec && (
                    <InteractiveVisual
                      spec={exp.visual_spec}
                      language={exp.language}
                    />
                  )}

                  <div className="row">
                    {editingId === exp.id ? (
                      <button
                        onClick={() =>
                          handleApproval(
                            "explanation",
                            exp.id,
                            "edited",
                            editedText
                          )
                        }
                        className="btn btn-primary btn-sm"
                      >
                        Save & Approve
                      </button>
                    ) : (
                      <>
                        <button
                          onClick={() =>
                            handleApproval("explanation", exp.id, "approved")
                          }
                          className="btn btn-success"
                        >
                          Approve
                        </button>
                        <button
                          onClick={() => {
                            setEditingId(exp.id);
                            setEditedText(exp.text);
                          }}
                          className="btn btn-sm"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() =>
                            handleApproval("explanation", exp.id, "rejected")
                          }
                          className="btn btn-danger"
                        >
                          Reject
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}

              {summary.approval_queue.worksheets.map((ws) => {
                let parsedDraft = ws.items_json;
                try {
                  parsedDraft = JSON.parse(ws.items_json).draft || ws.items_json;
                } catch {
                  // keep raw string
                }
                return (
                  <div key={`ws-${ws.id}`} className="queue-item worksheet">
                    <strong
                      style={{ fontSize: "0.8rem", color: "var(--amber)" }}
                    >
                      Worksheet Draft #{ws.id} • {ws.topic}
                    </strong>
                    <pre
                      style={{
                        margin: 0,
                        whiteSpace: "pre-wrap",
                        fontFamily: "inherit",
                        fontSize: "0.85rem",
                      }}
                    >
                      {parsedDraft}
                    </pre>
                    <div className="row">
                      <button
                        onClick={() =>
                          handleApproval("worksheet", ws.id, "approved")
                        }
                        className="btn btn-success"
                      >
                        Approve Worksheet
                      </button>
                      <button
                        onClick={() =>
                          handleApproval("worksheet", ws.id, "rejected")
                        }
                        className="btn btn-danger"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Audit Log */}
      <div className="card stack">
        <div className="row-between">
          <h3 style={{ margin: 0 }}>Decision Audit Log</h3>
          {(() => {
            const targetCls = classrooms.find((c) => c.id === selectedClassroomId);
            return targetCls ? (
              <span className="pill">
                [{targetCls.join_code}] {targetCls.subject_name}
              </span>
            ) : null;
          })()}
        </div>
        {audit.length === 0 ? (
          <p className="muted" style={{ margin: 0 }}>
            No routing or AI decisions logged for this classroom yet.
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Student</th>
                  <th>Step</th>
                  <th>Route / Model</th>
                  <th>Output</th>
                  <th>Latency</th>
                </tr>
              </thead>
              <tbody>
                {audit.slice(0, 15).map((row) => (
                  <tr key={row.id}>
                    <td>
                      <strong>{row.student_id}</strong>
                    </td>
                    <td>{row.step}</td>
                    <td style={{ color: "var(--primary)" }}>{row.route}</td>
                    <td>{row.output_summary}</td>
                    <td className="muted">{row.latency_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ClassroomMonitorPanel
        teacherId={user.id}
        teacherName={user.display_name}
        refreshSignal={monitorRefresh}
        onClassroomCreated={(newId) => {
          setManagedFileKey("");
          setSelectedClassroomId(newId);
          loadClassroomScope(newId);
        }}
      />
    </div>
  );
}