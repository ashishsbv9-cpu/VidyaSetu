export type Language = "en" | "hi" | "kn";
export type AnswerLanguage = Language;

export interface LocalizedText {
  en: string;
  hi: string;
  kn: string;
}

export interface VisualBarItem {
  label: LocalizedText;
  value: number;
  unit: string;
  color?: string | null;
}

export type VisualTemplate =
  | "fraction_compare"
  | "fraction_add"
  | "mixed_number"
  | "bar_breakdown"
  | "process_transfer";

export interface VisualSpec {
  template: VisualTemplate;
  title: LocalizedText;
  caption: LocalizedText;
  left_numerator?: number | null;
  left_denominator?: number | null;
  right_numerator?: number | null;
  right_denominator?: number | null;
  add_a_num?: number | null;
  add_a_den?: number | null;
  add_b_num?: number | null;
  add_b_den?: number | null;
  common_denominator?: number | null;
  result_num?: number | null;
  whole_units?: number | null;
  part_numerator?: number | null;
  part_denominator?: number | null;
  unit_name?: LocalizedText | null;
  bars?: VisualBarItem[];
  from_node?: LocalizedText | null;
  to_node?: LocalizedText | null;
  transfer_label?: LocalizedText | null;
  steps?: LocalizedText[];
}

export interface Student {
  id: string;
  display_name: string;
  avatar: string;
  language: Language;
}

export interface Question {
  id: number;
  concept_id: string;
  tier: "Easy" | "Medium" | "Hard" | string;
  prompt: string;
  options: string[];
}

export interface SyllabusFile {
  id: number;
  filename: string;
  topic: string;
  chunk_count: number;
  question_count: number;
  route: string;
  created_at: string;
}

export interface SessionStartResponse {
  session_id: number;
  student_id: string;
  syllabus_file: string;
  phase: "pre" | "post";
  questions: Question[];
}

export interface Diagnosis {
  correct: boolean;
  misconception_id: string | null;
  error_type: string;
  rationale: string;
}

export interface NextItem {
  rule: string;
  tier: string;
  why_this_question: string;
  hints_remaining: number;
  question: Question;
}

export interface AnswerResponse {
  diagnosis: Diagnosis;
  updated_score: number;
  next_item: NextItem;
}

export interface TutorResponse {
  explanation: string;
  citation: string;
  chunk_id: number | null;
  route: string;
  latency_ms: number;
  cache_hit: boolean;
  visual_spec?: VisualSpec | null;
}

export interface FollowupHistoryTurn {
  role: "student" | "tutor";
  content: string;
}

export interface TutorFollowupRequest {
  student_id: string;
  session_id?: number | null;
  question_id: number;
  user_message: string;
  chosen_option_index?: number | null;
  misconception_id?: string | null;
  language: Language;
  source_filename?: string;
  history?: FollowupHistoryTurn[];
}

export interface TutorFollowupResponse {
  reply: string;
  citation: string;
  route: string;
  latency_ms: number;
  suggested_followups: string[];
  visual_spec?: VisualSpec | null;
}

export interface StudentAskResponse {
  answer: string;
  citation: string;
  syllabus_file: string;
  language: AnswerLanguage;
  route: string;
  latency_ms: number;
  visual_spec?: VisualSpec | null;
}

export interface StudentResult {
  student_id: string;
  syllabus_file?: string | null;
  pre_score: number;
  post_score: number;
  delta: number;
}

export interface HealthStatus {
  online: boolean;
  badge: string;
  cached: boolean;
  groq_model: string;
  ollama_model: string;
}

export interface PendingExplanation {
  id: number;
  student_id: string;
  misconception_id: string;
  language: Language;
  text: string;
  citation: string;
  status: string;
  visual_spec?: VisualSpec | null;
}

export interface PendingWorksheet {
  id: number;
  topic: string;
  items_json: string;
  status: string;
}

export interface TeacherSummary {
  class_summary: string;
  misconception_chart: Record<string, number>;
  student_deltas: Array<{
    student_id: string;
    name: string;
    pre_score: number | null;
    post_score: number | null;
    delta: number | null;
  }>;
  approval_queue: {
    explanations: PendingExplanation[];
    worksheets: PendingWorksheet[];
  };
}

export interface AuditDecision {
  id: number;
  student_id: string;
  step: string;
  rule_or_model: string;
  input_summary: string;
  output_summary: string;
  route: string;
  latency_ms: number;
  ts: string;
}

export interface VoiceTranscribeResponse {
  available: boolean;
  text: string;
  language: Language;
  route: string;
  latency_ms: number;
  message?: string;
}

export type VoiceSpeakResult =
  | { available: true; audioBlob: Blob; route: string }
  | {
      available: false;
      language: Language;
      route: string;
      cleaned_text?: string;
      fallback?: string;
      reason: string;
    };