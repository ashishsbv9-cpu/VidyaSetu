import type {
  AnswerLanguage,
  AnswerResponse,
  AuditDecision,
  AuthResponse,
  AuthUser,
  ClassroomInfo,
  HealthStatus,
  Language,
  LoginPayload,
  RegisterPayload,
  SessionStartResponse,
  Student,
  StudentAskResponse,
  StudentResult,
  SyllabusFile,
  TeacherQuestion,
  TeacherSummary,
  TutorFollowupRequest,
  TutorFollowupResponse,
  TutorResponse,
  VoiceSpeakResult,
  VoiceTranscribeResponse,
} from "./types";

const BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const TOKEN_KEY = "vidyasetu_token";
const USER_KEY = "vidyasetu_user";

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getStoredUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

export function setStoredAuth(token: string, user: AuthUser): void {
  try {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  } catch {
    // ignore storage errors
  }
}

export function clearStoredAuth(): void {
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  } catch {
    // ignore storage errors
  }
}

async function parseErrorMessage(res: Response): Promise<string> {
  const errText = await res.text();
  if (!errText) return `HTTP ${res.status}`;
  try {
    const parsed = JSON.parse(errText) as { detail?: string };
    if (parsed && typeof parsed.detail === "string") {
      return parsed.detail;
    }
  } catch {
    // plain text error
  }
  return errText;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init?.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(`${BASE_URL}${path}`, { ...init, headers });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return res.json() as Promise<T>;
}

export const api = {
  register: (payload: RegisterPayload) =>
    request<AuthResponse>("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  login: (payload: LoginPayload) =>
    request<AuthResponse>("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getMe: () => request<{ user: AuthUser }>("/api/auth/me"),

  getHealth: (force = false) =>
    request<HealthStatus>(`/api/health/llm?force=${force}`),

  getSyllabi: (params?: { classroom_id?: string; teacher_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.classroom_id) qs.set("classroom_id", params.classroom_id);
    if (params?.teacher_id) qs.set("teacher_id", params.teacher_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ syllabi: SyllabusFile[] }>(`/api/syllabi${suffix}`);
  },

  getClassrooms: (params?: {
    grade?: string;
    subject?: string;
    topic?: string;
    teacher_id?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.grade) qs.set("grade", params.grade);
    if (params?.subject) qs.set("subject", params.subject);
    if (params?.topic) qs.set("topic", params.topic);
    if (params?.teacher_id) qs.set("teacher_id", params.teacher_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ classrooms: ClassroomInfo[] }>(`/api/classrooms${suffix}`);
  },

  createClassroom: (payload: {
    subject_name: string;
    topic: string;
    grade?: string;
    section?: string;
    teacher_id?: string;
    teacher_name?: string;
  }) =>
    request<ClassroomInfo>("/api/classrooms/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getStudents: () => request<{ students: Student[] }>("/api/students"),

  startSession: (
    student_id: string,
    phase: "pre" | "post",
    language: Language,
    syllabus_file?: string,
    classroom_id?: string
  ) =>
    request<SessionStartResponse>("/api/session/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        student_id,
        phase,
        language,
        syllabus_file,
        classroom_id,
      }),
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
      classroom_id?: string;
      chosen_option_index?: number;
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
        classroom_id: options?.classroom_id,
        chosen_option_index: options?.chosen_option_index,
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
      classroom_id?: string;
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
        classroom_id: options?.classroom_id,
      }),
    }),

  getResult: (student_id: string, syllabus_file?: string, classroom_id?: string) => {
    const qs = new URLSearchParams();
    if (syllabus_file) qs.set("syllabus_file", syllabus_file);
    if (classroom_id) qs.set("classroom_id", classroom_id);
    const q = qs.toString() ? `?${qs.toString()}` : "";
    return request<StudentResult>(`/api/result/${student_id}${q}`);
  },

  uploadTxt: (
    file: File,
    topic?: string,
    classroom_id?: string,
    num_questions = 6
  ) => {
    const form = new FormData();
    form.append("file", file);
    if (topic) form.append("topic", topic);
    if (classroom_id) form.append("classroom_id", classroom_id);
    form.append("num_questions", String(num_questions));
    return request<{
      status: string;
      filename: string;
      display_filename?: string;
      classroom_id?: string | null;
      topic: string;
      chunks_created: number;
      questions_created: number;
      route: string;
    }>("/teacher/upload-txt", { method: "POST", body: form });
  },

  regenerateQuestions: (
    syllabus_file: string,
    num_questions = 6,
    classroom_id?: string,
    topic?: string,
    chapter?: string
  ) =>
    request<{
      status: string;
      filename: string;
      display_filename?: string;
      topic: string;
      chunks_created: number;
      questions_created: number;
      route: string;
    }>("/teacher/regenerate-questions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        syllabus_file,
        num_questions,
        classroom_id,
        topic,
        chapter: chapter || undefined,
      }),
    }),

  getTeacherQuestions: (syllabus_file: string, classroom_id?: string) => {
    const qs = new URLSearchParams({ syllabus_file });
    if (classroom_id) qs.set("classroom_id", classroom_id);
    return request<{
      syllabus_file: string;
      questions: TeacherQuestion[];
      chapters?: string[];
    }>(`/teacher/questions?${qs.toString()}`);
  },

  createTeacherQuestion: (payload: {
    syllabus_file: string;
    classroom_id?: string;
    phase: "pre" | "post";
    tier: "Easy" | "Medium" | "Hard";
    concept_id?: string;
    text_en: string;
    options: string[];
    correct_index: number;
    misconception_tag?: string;
  }) =>
    request<{ question: TeacherQuestion }>("/teacher/questions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  updateTeacherQuestion: (
    questionId: number,
    payload: {
      classroom_id?: string;
      phase?: "pre" | "post";
      tier?: "Easy" | "Medium" | "Hard";
      concept_id?: string;
      text_en?: string;
      options?: string[];
      correct_index?: number;
      misconception_tag?: string;
    }
  ) =>
    request<{ question: TeacherQuestion }>(`/teacher/questions/${questionId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  deleteTeacherQuestion: (questionId: number, classroom_id?: string) => {
    const q = classroom_id ? `?classroom_id=${encodeURIComponent(classroom_id)}` : "";
    return request<{ status: string; id: number }>(
      `/teacher/questions/${questionId}${q}`,
      { method: "DELETE" }
    );
  },

  getTeacherSummary: (params?: { teacher_id?: string; classroom_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.teacher_id) qs.set("teacher_id", params.teacher_id);
    if (params?.classroom_id) qs.set("classroom_id", params.classroom_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<TeacherSummary>(`/api/teacher/summary${suffix}`);
  },

  draftWorksheet: (
    topic: string,
    language: Language,
    target_misconception?: string,
    classroom_id?: string
  ) =>
    request<{ worksheet_id: number; status: string; draft: string; route: string }>(
      "/api/teacher/draft-worksheet",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic,
          language,
          target_misconception,
          classroom_id,
        }),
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

  getAudit: (params?: {
    student_id?: string;
    teacher_id?: string;
    classroom_id?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.student_id) qs.set("student_id", params.student_id);
    if (params?.teacher_id) qs.set("teacher_id", params.teacher_id);
    if (params?.classroom_id) qs.set("classroom_id", params.classroom_id);
    const q = qs.toString() ? `?${qs.toString()}` : "";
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
    const token = getStoredToken();
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await fetch(`${BASE_URL}/api/voice/speak`, {
      method: "POST",
      headers,
      body: JSON.stringify({ text, language, student_id: studentId }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorMessage(res));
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