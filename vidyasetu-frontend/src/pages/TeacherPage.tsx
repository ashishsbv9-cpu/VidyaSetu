import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { InteractiveVisual } from "../components/InteractiveVisual";
import type {
  AuditDecision,
  Language,
  SyllabusFile,
  TeacherSummary,
} from "../types";

export function TeacherPage() {
  const [summary, setSummary] = useState<TeacherSummary | null>(null);
  const [audit, setAudit] = useState<AuditDecision[]>([]);
  const [syllabi, setSyllabi] = useState<SyllabusFile[]>([]);
  const [txtFile, setTxtFile] = useState<File | null>(null);
  const [topic, setTopic] = useState("Class 6 Mathematics - Fractions");
  const [wsLang, setWsLang] = useState<Language>("en");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editedText, setEditedText] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [loading, setLoading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadData = async () => {
    try {
      const [sumData, auditData, syllabiData] = await Promise.all([
        api.getTeacherSummary(),
        api.getAudit(),
        api.getSyllabi(),
      ]);
      setSummary(sumData);
      setAudit(auditData.decisions);
      setSyllabi(syllabiData.syllabi);
    } catch (e: unknown) {
      setStatusMsg(
        e instanceof Error ? e.message : "Failed to load teacher data"
      );
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!txtFile) return;
    setLoading(true);
    setStatusMsg("");
    try {
      const res = await api.uploadTxt(txtFile, topic);
      setStatusMsg(
        `Uploaded "${res.filename}" (${res.chunks_created} chunks indexed, ${res.questions_created} questions generated via ${res.route}).`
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
      const res = await api.draftWorksheet(topic, wsLang);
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
          <h1 style={{ margin: "0 0 4px" }}>Teacher Control & Insights</h1>
          <p className="muted" style={{ margin: 0 }}>
            Upload syllabus `.txt` to auto-generate student questions, inspect
            class misconceptions, and approve AI outputs.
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
          <h3 style={{ margin: 0 }}>1. Upload Syllabus (.txt)</h3>
          <p className="muted" style={{ margin: 0 }}>
            Uploading a `.txt` file indexes its sections and generates pre/post
            questions that students can select by filename.
          </p>
          <input
            type="text"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            className="input"
            placeholder="Active topic (optional)"
          />
          <input
            ref={fileInputRef}
            type="file"
            accept=".txt"
            onChange={(e) => setTxtFile(e.target.files?.[0] || null)}
          />
          <button
            type="submit"
            disabled={!txtFile || loading}
            className="btn btn-primary"
          >
            {loading ? "Indexing & Generating Questions..." : "Upload & Generate Questions"}
          </button>
        </form>

        <div className="card stack">
          <h3 style={{ margin: 0 }}>2. Draft Remedial Worksheet</h3>
          <p className="muted" style={{ margin: 0 }}>
            AI drafts stay pending in the approval gate until you sign off.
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
              disabled={loading}
              className="btn btn-dark"
            >
              Generate Draft
            </button>
          </div>
        </div>
      </div>

      {/* Uploaded Syllabus Files Available to Students */}
      <div className="card stack">
        <h3 style={{ margin: 0 }}>Uploaded Syllabus Files (Selectable by Students)</h3>
        {syllabi.length === 0 ? (
          <p className="muted" style={{ margin: 0 }}>
            No syllabus files registered yet.
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Filename</th>
                  <th>Topic</th>
                  <th>Chunks</th>
                  <th>Questions</th>
                  <th>Generation Route</th>
                </tr>
              </thead>
              <tbody>
                {syllabi.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong>{item.filename}</strong>
                    </td>
                    <td>{item.topic}</td>
                    <td>{item.chunk_count}</td>
                    <td>
                      {item.question_count > 0
                        ? `${item.question_count} ready`
                        : "Auto-generates on start"}
                    </td>
                    <td style={{ color: "var(--primary)" }}>{item.route}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Summary & Deltas */}
      {summary && (
        <div className="grid-2">
          <div className="card stack">
            <h3 style={{ margin: 0 }}>Class Summary</h3>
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
            <h3 style={{ margin: 0 }}>Student Before / After Deltas</h3>
            {summary.student_deltas.map((st) => (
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
            ))}
          </div>
        </div>
      )}

      {/* Teacher Approval Gate */}
      {summary && (
        <div className="card stack">
          <h3 style={{ margin: 0 }}>
            Teacher Approval Gate (Nothing reaches students without sign-off)
          </h3>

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
        <h3 style={{ margin: 0 }}>Decision Audit Log</h3>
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
      </div>
    </div>
  );
}