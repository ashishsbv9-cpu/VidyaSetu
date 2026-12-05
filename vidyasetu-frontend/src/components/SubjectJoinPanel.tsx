import { Component, type ReactNode, useEffect, useState } from "react";
import { getStoredToken } from "../api";
import type {
  ClassroomFileItem,
  ClassroomInfo,
  Language,
} from "../types";
import { getClassroomCopy } from "../utils/classroomI18n";
import { FileQnaBox } from "./FileQnaBox";

const BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

interface ClassroomMaterialChunk {
  id: number;
  syllabus_file: string;
  text_en: string;
  text_hi: string;
  text_kn?: string | null;
  source_label: string;
  page: number;
}

interface ClassroomMaterialWorksheet {
  id: number;
  topic: string;
  items_json: string;
  status: string;
}

interface SubjectJoinPanelProps {
  studentId: string;
  language: Language;
  onChangeLanguage: (lang: Language) => void;
  activeClassroom: ClassroomInfo | null;
  onSelectClassroom: (cls: ClassroomInfo | null) => void;
  selectedFileKey: string;
  onSelectFileKey: (syllabusFile: string) => void;
  onStartClassroomPractice: (
    classroom: ClassroomInfo,
    fileItem: ClassroomFileItem
  ) => void;
}

class SubjectPanelErrorBoundary extends Component<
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
      return null;
    }
    return this.props.children;
  }
}

function authHeaders(extra?: Record<string, string>): HeadersInit {
  const token = getStoredToken();
  const h: Record<string, string> = { ...(extra || {}) };
  if (token) h["Authorization"] = `Bearer ${token}`;
  return h;
}

function SubjectJoinInner({
  studentId,
  language,
  onChangeLanguage,
  activeClassroom,
  onSelectClassroom,
  selectedFileKey,
  onSelectFileKey,
  onStartClassroomPractice,
}: SubjectJoinPanelProps) {
  const copy = getClassroomCopy(language);
  const [joinCode, setJoinCode] = useState("");
  const [joining, setJoining] = useState(false);
  const [joinedList, setJoinedList] = useState<ClassroomInfo[]>([]);
  const [files, setFiles] = useState<ClassroomFileItem[]>([]);
  const [chunks, setChunks] = useState<ClassroomMaterialChunk[]>([]);
  const [worksheets, setWorksheets] = useState<ClassroomMaterialWorksheet[]>([]);
  const [loadingMaterials, setLoadingMaterials] = useState(false);
  const [offlineMsg, setOfflineMsg] = useState("");
  const [refreshTick, setRefreshTick] = useState(0);

  useEffect(() => {
    if (!studentId) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(
          `${BASE_URL}/api/classrooms/student/${encodeURIComponent(studentId)}`,
          { headers: authHeaders() }
        );
        if (!res.ok) return;
        const data = (await res.json()) as { classrooms: ClassroomInfo[] };
        if (!cancelled) {
          setJoinedList(data.classrooms || []);
          setOfflineMsg("");
        }
      } catch {
        if (!cancelled) {
          setOfflineMsg(copy.offlineMaterials);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [studentId, copy.offlineMaterials, refreshTick]);

  useEffect(() => {
    const handleFocus = () => setRefreshTick((t) => t + 1);
    window.addEventListener("focus", handleFocus);
    return () => window.removeEventListener("focus", handleFocus);
  }, []);

  useEffect(() => {
    if (!activeClassroom) {
      return;
    }
    let cancelled = false;
    (async () => {
      setLoadingMaterials(true);
      setOfflineMsg("");
      try {
        const res = await fetch(
          `${BASE_URL}/api/classrooms/${encodeURIComponent(
            activeClassroom.join_code
          )}/materials?student_id=${encodeURIComponent(
            studentId
          )}&strict=true&language=${encodeURIComponent(language)}`,
          { headers: authHeaders() }
        );
        if (!res.ok) {
          const raw = await res.text();
          throw new Error(raw || `HTTP ${res.status}`);
        }
        const data = (await res.json()) as {
          files: ClassroomFileItem[];
          chunks: ClassroomMaterialChunk[];
          worksheets: ClassroomMaterialWorksheet[];
        };
        if (!cancelled) {
          const nextFiles = data.files || [];
          setFiles(nextFiles);
          setChunks(data.chunks || []);
          setWorksheets(data.worksheets || []);
          if (!nextFiles.some((f) => f.syllabus_file === selectedFileKey)) {
            onSelectFileKey(nextFiles[0]?.syllabus_file || "");
          }
        }
      } catch (e: unknown) {
        if (!cancelled) {
          setFiles([]);
          setChunks([]);
          setWorksheets([]);
          setOfflineMsg(
            e instanceof Error ? e.message : copy.offlineMaterials
          );
        }
      } finally {
        if (!cancelled) setLoadingMaterials(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [
    activeClassroom,
    studentId,
    language,
    copy.offlineMaterials,
    refreshTick,
    selectedFileKey,
    onSelectFileKey,
  ]);

  const handleJoin = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = joinCode.trim().toUpperCase();
    if (!cleaned || !studentId) return;
    setJoining(true);
    setOfflineMsg("");
    try {
      const res = await fetch(`${BASE_URL}/api/classrooms/join`, {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ student_id: studentId, join_code: cleaned }),
      });
      if (!res.ok) {
        const raw = await res.text();
        let msg = raw || `HTTP ${res.status}`;
        try {
          const parsed = JSON.parse(raw) as { detail?: string };
          if (parsed?.detail) msg = parsed.detail;
        } catch {
          // keep raw
        }
        setOfflineMsg(msg);
        return;
      }
      const data = (await res.json()) as { classroom: ClassroomInfo };
      setJoinCode("");
      setJoinedList((prev) => {
        const without = prev.filter(
          (c) => c.join_code !== data.classroom.join_code
        );
        return [data.classroom, ...without];
      });
      onSelectFileKey("");
      onSelectClassroom(data.classroom);
    } catch {
      setOfflineMsg(copy.offlineMaterials);
    } finally {
      setJoining(false);
    }
  };

  if (activeClassroom) {
    const activeFile =
      files.find((f) => f.syllabus_file === selectedFileKey) || files[0] || null;
    const filteredChunks = activeFile
      ? chunks.filter((ch) => ch.syllabus_file === activeFile.syllabus_file)
      : chunks;

    return (
      <div className="stack" style={{ gap: "14px" }}>
        <div className="card stack" style={{ gap: "12px" }}>
          <div className="row-between">
            <div>
              <div className="row" style={{ gap: "8px", marginBottom: "4px" }}>
                <span className="pill">Code: {activeClassroom.join_code}</span>
                {activeClassroom.grade && (
                  <span className="pill">{activeClassroom.grade}</span>
                )}
                {activeClassroom.teacher_name && (
                  <span className="muted">
                    Teacher: {activeClassroom.teacher_name}
                  </span>
                )}
              </div>
              <h2 style={{ margin: 0, fontSize: "1.15rem" }}>
                {activeClassroom.subject_name} — {activeClassroom.topic}
              </h2>
              <p className="muted" style={{ margin: "2px 0 0" }}>
                Private classroom workspace: only study files and questions
                uploaded to this class appear here.
              </p>
            </div>
            <div className="row" style={{ gap: "8px" }}>
              <button
                type="button"
                onClick={() => setRefreshTick((t) => t + 1)}
                className="btn btn-sm"
              >
                Refresh Class
              </button>
              <button
                type="button"
                onClick={() => {
                  onSelectClassroom(null);
                  onSelectFileKey("");
                }}
                className="btn btn-sm"
              >
                ← My Classrooms
              </button>
            </div>
          </div>

          {offlineMsg && <div className="alert alert-info">{offlineMsg}</div>}

          {loadingMaterials ? (
            <span className="muted">{copy.loading}</span>
          ) : files.length === 0 ? (
            <div className="alert alert-info">
              No study files have been uploaded inside{" "}
              <strong>{activeClassroom.subject_name}</strong> yet. Ask your
              teacher to upload a `.pdf` or `.txt` file to this classroom.
            </div>
          ) : (
            <>
              <div className="stack" style={{ gap: "6px" }}>
                <div className="row-between">
                  <strong style={{ fontSize: "0.9rem" }}>
                    Select Study Material Inside {activeClassroom.subject_name}
                  </strong>
                  {activeFile && (
                    <span className="pill">
                      {(activeFile.question_count ?? 0) > 0
                        ? `${activeFile.question_count} questions ready`
                        : "Questions generate on start"}
                    </span>
                  )}
                </div>

                <select
                  value={activeFile?.syllabus_file || ""}
                  onChange={(e) => onSelectFileKey(e.target.value)}
                  className="select"
                >
                  {files.map((item) => (
                    <option key={item.syllabus_file} value={item.syllabus_file}>
                      {item.display_filename} — {item.topic} (
                      {(item.question_count ?? 0) > 0
                        ? `${item.question_count} Qs`
                        : "auto-generate"}
                      )
                    </option>
                  ))}
                </select>
              </div>

              <div className="row-between">
                <div className="row" style={{ gap: "6px" }}>
                  <span className="muted">Language:</span>
                  <button
                    type="button"
                    onClick={() => onChangeLanguage("en")}
                    className={`btn btn-sm ${
                      language === "en" ? "btn-primary" : ""
                    }`}
                  >
                    English
                  </button>
                  <button
                    type="button"
                    onClick={() => onChangeLanguage("hi")}
                    className={`btn btn-sm ${
                      language === "hi" ? "btn-primary" : ""
                    }`}
                  >
                    हिंदी
                  </button>
                  <button
                    type="button"
                    onClick={() => onChangeLanguage("kn")}
                    className={`btn btn-sm ${
                      language === "kn" ? "btn-primary" : ""
                    }`}
                  >
                    ಕನ್ನಡ
                  </button>
                </div>

                <button
                  type="button"
                  disabled={!activeFile}
                  onClick={() => {
                    if (activeFile) {
                      onStartClassroomPractice(activeClassroom, activeFile);
                    }
                  }}
                  className="btn btn-primary"
                >
                  {copy.startQuizTutor}
                </button>
              </div>

              {filteredChunks.length > 0 && (
                <div className="stack" style={{ gap: "8px", marginTop: "4px" }}>
                  <strong style={{ fontSize: "0.85rem" }}>
                    {copy.studyMaterials}: {activeFile?.display_filename}
                  </strong>
                  {filteredChunks.slice(0, 4).map((ch) => (
                    <div
                      key={ch.id}
                      className="tutor-box stack"
                      style={{ gap: "4px" }}
                    >
                      <span
                        className="pill"
                        style={{ background: "#fff", alignSelf: "flex-start" }}
                      >
                        {ch.source_label}, p. {ch.page}
                      </span>
                      <p style={{ margin: 0, fontSize: "0.85rem" }}>
                        {language === "kn" && ch.text_kn
                          ? ch.text_kn
                          : language === "hi" && ch.text_hi
                          ? ch.text_hi
                          : ch.text_en}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}

          {!loadingMaterials && worksheets.length > 0 && (
            <div className="stack" style={{ gap: "8px", marginTop: "6px" }}>
              <div className="row-between">
                <strong style={{ fontSize: "0.9rem" }}>
                  📝 {copy.approvedWorksheets} ({worksheets.length})
                </strong>
                <span className="pill" style={{ background: "#DCFCE7" }}>
                  Teacher Approved ✓
                </span>
              </div>
              {worksheets.map((ws) => {
                let body = ws.items_json;
                try {
                  body =
                    (JSON.parse(ws.items_json) as { draft?: string }).draft ||
                    ws.items_json;
                } catch {
                  // keep raw
                }
                return (
                  <div key={ws.id} className="queue-item worksheet stack" style={{ gap: "6px" }}>
                    <div className="row-between">
                      <strong>{ws.topic}</strong>
                      <button
                        type="button"
                        onClick={() => window.print()}
                        className="btn btn-sm"
                      >
                        {copy.printWorksheet}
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
        </div>

        {activeFile && (
          <FileQnaBox
            syllabusFile={activeFile.syllabus_file}
            displayFilename={activeFile.display_filename}
            classroomId={activeClassroom.id}
            studentId={studentId}
            defaultLanguage={language}
          />
        )}
      </div>
    );
  }

  return (
    <div className="card stack" style={{ gap: "14px" }}>
      <div className="row-between">
        <div>
          <strong style={{ fontSize: "1rem" }}>{copy.joinTitle}</strong>
          <p className="muted" style={{ margin: "2px 0 0" }}>
            {copy.joinSubtitle}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setRefreshTick((t) => t + 1)}
          className="btn btn-sm"
        >
          Refresh Classes
        </button>
      </div>

      <form onSubmit={handleJoin} className="row" style={{ gap: "8px" }}>
        <input
          type="text"
          maxLength={6}
          value={joinCode}
          onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
          placeholder={copy.joinPlaceholder}
          className="input"
          style={{
            maxWidth: "240px",
            textTransform: "uppercase",
            letterSpacing: "1px",
          }}
        />
        <button
          type="submit"
          disabled={joining || joinCode.trim().length < 4}
          className="btn btn-primary btn-sm"
        >
          {joining ? copy.joining : copy.joinBtn}
        </button>
      </form>

      {offlineMsg && <div className="alert alert-info">{offlineMsg}</div>}

      <div className="stack" style={{ gap: "8px" }}>
        <span className="muted" style={{ fontWeight: 600 }}>
          {copy.joinedSubjects} (click a class to open its private materials &
          quiz)
        </span>
        {joinedList.length === 0 ? (
          <p className="muted" style={{ margin: 0 }}>
            {copy.noJoinedSubjects}
          </p>
        ) : (
          <div className="grid-2" style={{ gap: "10px" }}>
            {joinedList.map((cls) => (
              <div
                key={cls.id}
                className="queue-item stack"
                style={{ gap: "6px", justifyContent: "space-between" }}
              >
                <div>
                  <div className="row-between">
                    <span className="pill">{cls.join_code}</span>
                    {cls.grade && <span className="muted">{cls.grade}</span>}
                  </div>
                  <strong style={{ display: "block", marginTop: "6px" }}>
                    {cls.subject_name}
                  </strong>
                  <div className="muted">{cls.topic}</div>
                  {cls.teacher_name && (
                    <div className="muted" style={{ fontSize: "0.75rem" }}>
                      Teacher: {cls.teacher_name}
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => {
                    onSelectFileKey("");
                    onSelectClassroom(cls);
                  }}
                  className="btn btn-primary btn-sm"
                >
                  Enter Classroom →
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function SubjectJoinPanel(props: SubjectJoinPanelProps) {
  return (
    <SubjectPanelErrorBoundary>
      <SubjectJoinInner {...props} />
    </SubjectPanelErrorBoundary>
  );
}
