import { Component, type ReactNode, useEffect, useState } from "react";
import { getStoredToken } from "../api";
import { CLASSROOM_I18N, type ClassroomLang } from "../utils/classroomI18n";

interface ClassroomMonitorPanelProps {
  teacherId?: string;
  teacherName?: string;
  refreshSignal?: number;
  onClassroomCreated?: (classroomId: string) => void;
}

const BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

interface ClassroomRecord {
  id: string;
  subject_name: string;
  topic: string;
  grade: string | null;
  section: string | null;
  join_code: string;
  created_at: string;
  student_count: number;
}

interface MonitorStudentRow {
  student_id: string;
  display_name: string;
  language: string;
  pre_score: number | null;
  post_score: number | null;
  delta: number | null;
  attempts: number;
  top_misconception: string | null;
  last_active: string | null;
  status: string;
}

interface MonitorPayload {
  classroom: ClassroomRecord;
  summary: {
    enrolled_count: number;
    active_count: number;
    avg_pre: number | null;
    avg_post: number | null;
    avg_delta: number | null;
    misconception_distribution: Record<string, number>;
    routes_used: Record<string, number>;
    avg_latency_ms: number;
  };
  students: MonitorStudentRow[];
}

interface InsightsPayload {
  classroom: ClassroomRecord;
  who_needs_help_now: Array<{
    student_id: string;
    display_name: string;
    urgency: number;
    reason: string;
    reasons: string[];
    top_misconception: string | null;
  }>;
  teach_tomorrow: Array<{
    misconception_id: string;
    students_affected: number;
    suggested_focus: string;
  }>;
  summary_lines: string[];
}

class ClassroomPanelErrorBoundary extends Component<
  { children: ReactNode },
  { hasError: boolean }
> {
  constructor(props: { children: ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="card">
          <div className="muted">
            Classroom monitoring panel is temporarily unavailable.
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init?.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(`${BASE_URL}${path}`, { ...init, headers });
  if (!res.ok) {
    const raw = await res.text();
    try {
      const parsed = JSON.parse(raw) as { detail?: string };
      if (parsed?.detail) throw new Error(parsed.detail);
    } catch {
      // fall through
    }
    throw new Error(raw || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

function MisconceptionSvgChart({
  distribution,
}: {
  distribution: Record<string, number>;
}) {
  const keys = ["M1", "M2", "M3", "M4", "M5"];
  const maxVal = Math.max(1, ...keys.map((k) => distribution[k] ?? 0));

  return (
    <svg
      viewBox="0 0 360 120"
      width="100%"
      style={{ maxWidth: "420px", display: "block" }}
      role="img"
      aria-label="Misconception distribution M1 to M5"
    >
      {keys.map((k, idx) => {
        const count = distribution[k] ?? 0;
        const barH = Math.round((count / maxVal) * 70);
        const x = 22 + idx * 66;
        const y = 84 - barH;
        return (
          <g key={k}>
            <rect
              x={x}
              y={14}
              width={40}
              height={70}
              rx={6}
              fill="#f1f5f9"
            />
            <rect
              x={x}
              y={y}
              width={40}
              height={barH}
              rx={6}
              fill="#4f46e5"
            />
            <text
              x={x + 20}
              y={y > 24 ? y - 4 : 26}
              textAnchor="middle"
              fontSize="11"
              fontWeight="700"
              fill={y > 24 ? "#1e293b" : "#ffffff"}
            >
              {count}
            </text>
            <text
              x={x + 20}
              y={104}
              textAnchor="middle"
              fontSize="12"
              fontWeight="600"
              fill="#475569"
            >
              {k}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function ClassroomMonitorInner({
  teacherId,
  teacherName,
  refreshSignal = 0,
  onClassroomCreated,
}: ClassroomMonitorPanelProps) {
  const [open, setOpen] = useState(false);
  const [lang, setLang] = useState<ClassroomLang>("en");
  const copy = CLASSROOM_I18N[lang];

  const [subjectName, setSubjectName] = useState("");
  const [topic, setTopic] = useState("");
  const [grade, setGrade] = useState("");
  const [section, setSection] = useState("");
  const [creating, setCreating] = useState(false);
  const [lastCreatedCode, setLastCreatedCode] = useState("");
  const [copied, setCopied] = useState(false);

  const [filterGrade, setFilterGrade] = useState("");
  const [filterSubject, setFilterSubject] = useState("");
  const [filterTopic, setFilterTopic] = useState("");

  const [classrooms, setClassrooms] = useState<ClassroomRecord[]>([]);
  const [selectedCode, setSelectedCode] = useState("");
  const [monitor, setMonitor] = useState<MonitorPayload | null>(null);
  const [insights, setInsights] = useState<InsightsPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [sortField, setSortField] = useState<
    "display_name" | "pre_score" | "post_score" | "delta" | "attempts"
  >("display_name");
  const [sortAsc, setSortAsc] = useState(true);

  const refreshClassrooms = async (preferredCode?: string) => {
    const params = new URLSearchParams();
    if (filterGrade.trim()) params.set("grade", filterGrade.trim());
    if (filterSubject.trim()) params.set("subject", filterSubject.trim());
    if (filterTopic.trim()) params.set("topic", filterTopic.trim());
    if (teacherId) params.set("teacher_id", teacherId);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const data = await fetchJson<{ classrooms: ClassroomRecord[] }>(
      `/api/classrooms${qs}`
    );
    setClassrooms(data.classrooms);
    const nextCode =
      preferredCode ||
      (data.classrooms.some((c) => c.join_code === selectedCode)
        ? selectedCode
        : data.classrooms[0]?.join_code || "");
    setSelectedCode(nextCode);
    return nextCode;
  };

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    (async () => {
      try {
        const qs = teacherId ? `?teacher_id=${encodeURIComponent(teacherId)}` : "";
        const data = await fetchJson<{ classrooms: ClassroomRecord[] }>(
          `/api/classrooms${qs}`
        );
        if (cancelled) return;
        setClassrooms(data.classrooms);
        if (!selectedCode && data.classrooms[0]?.join_code) {
          setSelectedCode(data.classrooms[0].join_code);
        }
      } catch (e: unknown) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "Failed to load classrooms");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [open, selectedCode, teacherId, refreshSignal]);

  useEffect(() => {
    if (!open || !selectedCode) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError("");
      try {
        const [monData, insData] = await Promise.all([
          fetchJson<MonitorPayload>(`/api/classrooms/${selectedCode}/monitor`),
          fetchJson<InsightsPayload>(`/api/classrooms/${selectedCode}/insights`),
        ]);
        if (!cancelled) {
          setMonitor(monData);
          setInsights(insData);
        }
      } catch (e: unknown) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "Failed to load classroom monitor");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [open, selectedCode]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!subjectName.trim() || !topic.trim()) return;
    setCreating(true);
    setError("");
    try {
      const created = await fetchJson<ClassroomRecord>("/api/classrooms/create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          subject_name: subjectName.trim(),
          topic: topic.trim(),
          grade: grade.trim() || null,
          section: section.trim() || null,
          teacher_id: teacherId || null,
          teacher_name: teacherName || null,
        }),
      });
      setLastCreatedCode(created.join_code);
      setCopied(false);
      setSubjectName("");
      setTopic("");
      setGrade("");
      setSection("");
      await refreshClassrooms(created.join_code);
      onClassroomCreated?.(created.id);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to create classroom");
    } finally {
      setCreating(false);
    }
  };

  const handleApplyFilter = async () => {
    setError("");
    try {
      await refreshClassrooms();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Filter failed");
    }
  };

  const handleCopyCode = async () => {
    const code = lastCreatedCode || selectedCode;
    if (!code || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      // clipboard unavailable
    }
  };

  const handleSort = (
    field: "display_name" | "pre_score" | "post_score" | "delta" | "attempts"
  ) => {
    if (sortField === field) {
      setSortAsc(!sortAsc);
    } else {
      setSortField(field);
      setSortAsc(true);
    }
  };

  const sortedStudents = [...(monitor?.students || [])].sort((a, b) => {
    const av = a[sortField];
    const bv = b[sortField];
    if (av === null && bv === null) return 0;
    if (av === null) return 1;
    if (bv === null) return -1;
    if (typeof av === "string" && typeof bv === "string") {
      return sortAsc ? av.localeCompare(bv) : bv.localeCompare(av);
    }
    return sortAsc ? Number(av) - Number(bv) : Number(bv) - Number(av);
  });

  return (
    <div className="card stack">
      <style>{`
        @media print {
          body * { visibility: hidden !important; }
          #classroom-print-root, #classroom-print-root * { visibility: visible !important; }
          #classroom-print-root {
            position: absolute !important;
            left: 0; top: 0; width: 100%;
            background: #fff !important;
          }
          .no-print { display: none !important; }
        }
      `}</style>

      <div className="row-between no-print">
        <div>
          <h3 style={{ margin: "0 0 2px" }}>{copy.panelTitle}</h3>
          <p className="muted" style={{ margin: 0 }}>
            {copy.panelSubtitle}
          </p>
        </div>
        <div className="row" style={{ gap: "6px" }}>
          {open && (
            <>
              <button
                type="button"
                onClick={() => setLang("en")}
                className={`btn btn-sm ${lang === "en" ? "btn-primary" : ""}`}
              >
                EN
              </button>
              <button
                type="button"
                onClick={() => setLang("hi")}
                className={`btn btn-sm ${lang === "hi" ? "btn-primary" : ""}`}
              >
                हिंदी
              </button>
              <button
                type="button"
                onClick={() => setLang("kn")}
                className={`btn btn-sm ${lang === "kn" ? "btn-primary" : ""}`}
              >
                ಕನ್ನಡ
              </button>
            </>
          )}
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            className="btn btn-primary btn-sm"
          >
            {open ? copy.collapse : copy.expand}
          </button>
        </div>
      </div>

      {open && (
        <div className="stack">
          {error && <div className="alert alert-error no-print">{error}</div>}

          {/* Create Classroom Form */}
          <form onSubmit={handleCreate} className="queue-item stack no-print">
            <strong style={{ fontSize: "0.9rem" }}>{copy.createTitle}</strong>
            <div className="grid-4" style={{ gap: "10px" }}>
              <input
                type="text"
                value={subjectName}
                onChange={(e) => setSubjectName(e.target.value)}
                placeholder={copy.subjectLabel}
                className="input"
                required
              />
              <input
                type="text"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder={copy.topicLabel}
                className="input"
                required
              />
              <input
                type="text"
                value={grade}
                onChange={(e) => setGrade(e.target.value)}
                placeholder={copy.gradeLabel}
                className="input"
              />
              <input
                type="text"
                value={section}
                onChange={(e) => setSection(e.target.value)}
                placeholder={copy.sectionLabel}
                className="input"
              />
            </div>
            <div className="row-between">
              <button
                type="submit"
                disabled={creating || !subjectName.trim() || !topic.trim()}
                className="btn btn-dark btn-sm"
              >
                {creating ? copy.creating : copy.createBtn}
              </button>
              {lastCreatedCode && (
                <div className="row" style={{ gap: "8px" }}>
                  <span className="muted">{copy.codeCreated}</span>
                  <span
                    className="pill"
                    style={{
                      fontSize: "1.15rem",
                      letterSpacing: "2px",
                      background: "var(--primary-soft)",
                      color: "var(--primary)",
                    }}
                  >
                    {lastCreatedCode}
                  </span>
                  <button
                    type="button"
                    onClick={handleCopyCode}
                    className="btn btn-sm"
                  >
                    {copied ? copy.copied : copy.copyCode}
                  </button>
                </div>
              )}
            </div>
          </form>

          {/* Filter + Classroom Selector */}
          <div className="queue-item stack no-print">
            <div className="grid-4" style={{ gap: "8px" }}>
              <input
                type="text"
                value={filterGrade}
                onChange={(e) => setFilterGrade(e.target.value)}
                placeholder={copy.filterGrade}
                className="input"
              />
              <input
                type="text"
                value={filterSubject}
                onChange={(e) => setFilterSubject(e.target.value)}
                placeholder={copy.filterSubject}
                className="input"
              />
              <input
                type="text"
                value={filterTopic}
                onChange={(e) => setFilterTopic(e.target.value)}
                placeholder={copy.filterTopic}
                className="input"
              />
              <button
                type="button"
                onClick={handleApplyFilter}
                className="btn btn-sm"
              >
                {copy.selectClassroom}
              </button>
            </div>

            {classrooms.length === 0 ? (
              <p className="muted" style={{ margin: 0 }}>
                {copy.noClassrooms}
              </p>
            ) : (
              <div className="row-between">
                <select
                  value={selectedCode}
                  onChange={(e) => setSelectedCode(e.target.value)}
                  className="select"
                  style={{ flex: 1 }}
                >
                  {classrooms.map((c) => (
                    <option key={c.id} value={c.join_code}>
                      [{c.join_code}] {c.subject_name} — {c.topic}
                      {c.grade ? ` (Grade ${c.grade}${c.section ? `-${c.section}` : ""})` : ""} • {c.student_count} students
                    </option>
                  ))}
                </select>
                {selectedCode && (
                  <div className="row" style={{ gap: "6px" }}>
                    <a
                      href={`${BASE_URL}/api/classrooms/${encodeURIComponent(
                        selectedCode
                      )}/export.csv`}
                      download={`${selectedCode}_progress.csv`}
                      className="btn btn-sm"
                      style={{ textDecoration: "none" }}
                    >
                      {copy.downloadCsv}
                    </a>
                    <button
                      type="button"
                      onClick={() => window.print()}
                      className="btn btn-sm"
                    >
                      {copy.printReport}
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          {loading && <div className="muted">{copy.loading}</div>}

          {selectedCode && monitor && insights && (
            <div id="classroom-print-root" className="stack" style={{ gap: "14px" }}>
              <div className="row-between">
                <div>
                  <strong style={{ fontSize: "1.05rem" }}>
                    {monitor.classroom.subject_name} — {monitor.classroom.topic}
                  </strong>
                  <div className="muted">
                    Code: <strong>{monitor.classroom.join_code}</strong> •{" "}
                    {monitor.classroom.created_at?.slice(0, 10) ?? ""}
                  </div>
                </div>
                <div className="row" style={{ gap: "8px" }}>
                  <span className="pill">
                    {copy.enrolled}: {monitor.summary.enrolled_count}
                  </span>
                  <span className="pill">
                    {copy.active}: {monitor.summary.active_count}
                  </span>
                  <span className="pill">
                    {copy.avgDelta}:{" "}
                    {monitor.summary.avg_delta !== null
                      ? `${monitor.summary.avg_delta >= 0 ? "+" : ""}${monitor.summary.avg_delta}%`
                      : "-"}
                  </span>
                </div>
              </div>

              {/* Today's Action */}
              <div className="tutor-box stack" style={{ gap: "6px" }}>
                <strong style={{ fontSize: "0.82rem", color: "var(--amber)" }}>
                  {copy.todaysAction}
                </strong>
                {insights.summary_lines.map((line, i) => (
                  <div key={i} style={{ fontSize: "0.88rem" }}>
                    • {line}
                  </div>
                ))}
              </div>

              <div className="grid-2">
                {/* Who needs help now */}
                <div className="queue-item stack">
                  <strong style={{ fontSize: "0.85rem" }}>
                    {copy.whoNeedsHelp}
                  </strong>
                  {insights.who_needs_help_now.length === 0 ? (
                    <span className="muted">{copy.noFlagged}</span>
                  ) : (
                    insights.who_needs_help_now.map((st) => (
                      <div
                        key={st.student_id}
                        style={{
                          padding: "8px",
                          borderRadius: "8px",
                          background: "#fff1f2",
                          border: "1px solid #fecdd3",
                          fontSize: "0.82rem",
                        }}
                      >
                        <strong>{st.display_name}</strong>{" "}
                        <span className="muted">({st.student_id})</span>
                        <div className="row" style={{ gap: "4px", marginTop: "4px" }}>
                          {st.reasons.map((r, idx) => (
                            <span
                              key={idx}
                              className="pill"
                              style={{ background: "#fff", color: "var(--red)" }}
                            >
                              {r}
                            </span>
                          ))}
                        </div>
                      </div>
                    ))
                  )}
                </div>

                {/* Teach tomorrow + Misconception SVG chart */}
                <div className="queue-item stack">
                  <strong style={{ fontSize: "0.85rem" }}>
                    {copy.teachTomorrow}
                  </strong>
                  {insights.teach_tomorrow.length === 0 ? (
                    <span className="muted">{copy.noMisconceptions}</span>
                  ) : (
                    insights.teach_tomorrow.map((item) => (
                      <div
                        key={item.misconception_id}
                        style={{
                          padding: "8px",
                          borderRadius: "8px",
                          background: "var(--primary-soft)",
                          fontSize: "0.82rem",
                        }}
                      >
                        <strong>
                          {item.misconception_id} — {item.students_affected}{" "}
                          {copy.studentsAffected}
                        </strong>
                        <div className="muted">{item.suggested_focus}</div>
                      </div>
                    ))
                  )}

                  <strong style={{ fontSize: "0.8rem", marginTop: "4px" }}>
                    {copy.misconceptionChart}
                  </strong>
                  <MisconceptionSvgChart
                    distribution={monitor.summary.misconception_distribution}
                  />
                  <div className="muted" style={{ fontSize: "0.75rem" }}>
                    {copy.routesUsed}:{" "}
                    {JSON.stringify(monitor.summary.routes_used)} •{" "}
                    {monitor.summary.avg_latency_ms} ms
                  </div>
                </div>
              </div>

              {/* Sortable Student Progress Table */}
              <div className="stack" style={{ gap: "8px" }}>
                <strong style={{ fontSize: "0.85rem" }}>
                  {copy.studentProgress}
                </strong>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th
                          style={{ cursor: "pointer" }}
                          onClick={() => handleSort("display_name")}
                        >
                          {copy.colStudent}
                        </th>
                        <th
                          style={{ cursor: "pointer" }}
                          onClick={() => handleSort("pre_score")}
                        >
                          {copy.colPre}
                        </th>
                        <th
                          style={{ cursor: "pointer" }}
                          onClick={() => handleSort("post_score")}
                        >
                          {copy.colPost}
                        </th>
                        <th
                          style={{ cursor: "pointer" }}
                          onClick={() => handleSort("delta")}
                        >
                          {copy.colDelta}
                        </th>
                        <th
                          style={{ cursor: "pointer" }}
                          onClick={() => handleSort("attempts")}
                        >
                          {copy.colAttempts}
                        </th>
                        <th>{copy.colTopMisc}</th>
                        <th>{copy.colStatus}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sortedStudents.map((st) => (
                        <tr key={st.student_id}>
                          <td>
                            <strong>{st.display_name}</strong>
                          </td>
                          <td>{st.pre_score ?? "-"}</td>
                          <td>{st.post_score ?? "-"}</td>
                          <td>
                            {st.delta !== null
                              ? `${st.delta >= 0 ? "+" : ""}${st.delta}%`
                              : "-"}
                          </td>
                          <td>{st.attempts}</td>
                          <td>{st.top_misconception || "-"}</td>
                          <td>
                            <span className="pill">
                              {copy.statusMap[st.status] || st.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function ClassroomMonitorPanel(props: ClassroomMonitorPanelProps) {
  return (
    <ClassroomPanelErrorBoundary>
      <ClassroomMonitorInner {...props} />
    </ClassroomPanelErrorBoundary>
  );
}
