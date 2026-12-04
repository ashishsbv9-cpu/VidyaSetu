import type {
  AnswerLanguage,
  AnswerResponse,
  AuditDecision,
  HealthStatus,
  Language,
  SessionStartResponse,
  Student,
  StudentAskResponse,
  StudentResult,
  SyllabusFile,
  TeacherSummary,
  TutorFollowupRequest,
  TutorFollowupResponse,
  TutorResponse,
  VoiceSpeakResult,
  VoiceTranscribeResponse,
} from "./types";

const BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, init);
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: (force = false) =>
    request<HealthStatus>(`/api/health/llm?force=${force}`),

  getSyllabi: () =>
    request<{ syllabi: SyllabusFile[] }>("/api/syllabi"),

  getStudents: () => request<{ students: Student[] }>("/api/students"),

  startSession: (
    student_id: string,
    phase: "pre" | "post",
    language: Language,
    syllabus_file?: string
  ) =>
    request<SessionStartResponse>("/api/session/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ student_id, phase, language, syllabus_file }),
    }),

  submitAnswer: (
    session_id: number,
    question_id: number,
    chosen_option_index: number,
    hints_used = 0,
    is_adaptive = false
  ) =>
    request<AnswerResponse>("/api/answer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id,
        question_id,
        chosen_option_index,
        hints_used,
        is_adaptive,
      }),
    }),

  explainMisconception: (
    student_id: string,
    question_id: number,
    misconception_id: string,
    language: Language,
    syllabus_file?: string,
    options?: {
      source_filename?: string;
      chunk_id?: number;
      context_text?: string;
    }
  ) =>
    request<TutorResponse>("/api/tutor/explain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        student_id,
        question_id,
        misconception_id,
        language,
        syllabus_file,
        source_filename: options?.source_filename || syllabus_file,
        chunk_id: options?.chunk_id,
        context_text: options?.context_text,
      }),
    }),

  askTutorFollowup: (payload: TutorFollowupRequest) =>
    request<TutorFollowupResponse>("/api/tutor/followup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  askFileQuestion: (
    student_id: string,
    syllabus_file: string,
    question: string,
    language: AnswerLanguage,
    options?: {
      chunk_id?: number;
      context_text?: string;
    }
  ) =>
    request<StudentAskResponse>("/api/student/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        student_id,
        syllabus_file,
        question,
        language,
        chunk_id: options?.chunk_id,
        context_text: options?.context_text,
      }),
    }),

  getResult: (student_id: string, syllabus_file?: string) => {
    const q = syllabus_file
      ? `?syllabus_file=${encodeURIComponent(syllabus_file)}`
      : "";
    return request<StudentResult>(`/api/result/${student_id}${q}`);
  },

  uploadTxt: (file: File, topic?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (topic) form.append("topic", topic);
    return request<{
      status: string;
      filename: string;
      topic: string;
      chunks_created: number;
      questions_created: number;
      route: string;
    }>("/teacher/upload-txt", { method: "POST", body: form });
  },

  getTeacherSummary: () => request<TeacherSummary>("/api/teacher/summary"),

  draftWorksheet: (topic: string, language: Language, target_misconception?: string) =>
    request<{ worksheet_id: number; status: string; draft: string; route: string }>(
      "/api/teacher/draft-worksheet",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic, language, target_misconception }),
      }
    ),

  approveItem: (
    target_type: "explanation" | "worksheet",
    target_id: number,
    action: "approved" | "rejected" | "edited",
    edited_text?: string,
    teacher_note = ""
  ) =>
    request<{ status: string }>("/api/teacher/approve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_type,
        target_id,
        action,
        edited_text,
        teacher_note,
      }),
    }),

  getAudit: (student_id?: string) => {
    const q = student_id ? `?student_id=${encodeURIComponent(student_id)}` : "";
    return request<{ decisions: AuditDecision[] }>(`/api/audit${q}`);
  },

  transcribeVoice: (
    audioBlob: Blob,
    language: Language,
    studentId?: string
  ) => {
    const form = new FormData();
    const ext = audioBlob.type.includes("wav")
      ? "wav"
      : audioBlob.type.includes("ogg")
      ? "ogg"
      : "webm";
    form.append("file", audioBlob, `recording.${ext}`);
    form.append("language", language);
    if (studentId) {
      form.append("student_id", studentId);
    }
    return request<VoiceTranscribeResponse>("/api/voice/transcribe", {
      method: "POST",
      body: form,
    });
  },

  synthesizeSpeech: async (
    text: string,
    language: Language,
    studentId?: string
  ): Promise<VoiceSpeakResult> => {
    const res = await fetch(`${BASE_URL}/api/voice/speak`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language, student_id: studentId }),
    });
    if (!res.ok) {
      const errText = await res.text();
      throw new Error(errText || `HTTP ${res.status}`);
    }
    const contentType = res.headers.get("content-type") || "";
    if (contentType.startsWith("audio/")) {
      const audioBlob = await res.blob();
      return {
        available: true,
        audioBlob,
        route: res.headers.get("x-voice-route") || "backend",
      };
    }
    return (await res.json()) as VoiceSpeakResult;
  },
};