from typing import Literal, Optional
from pydantic import BaseModel, Field

LanguageCode = Literal["en", "hi", "kn"]
UserRole = Literal["student", "teacher"]


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    role: UserRole
    language: LanguageCode = "en"
    avatar: Optional[str] = None


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1, max_length=128)
    role: Optional[UserRole] = None


class AuthUser(BaseModel):
    id: str
    email: str
    role: UserRole
    display_name: str
    avatar: str
    language: LanguageCode


class AuthResponse(BaseModel):
    token: str
    user: AuthUser


class LocalizedText(BaseModel):
    en: str
    hi: str = ""
    kn: str = ""


class VisualBarItem(BaseModel):
    label: LocalizedText
    value: float
    unit: str = "%"
    color: Optional[str] = None


class VisualCompareRow(BaseModel):
    aspect: LocalizedText
    left_val: LocalizedText
    right_val: LocalizedText
    winner: Literal["left", "right", "both"] = "right"


class VisualStageNode(BaseModel):
    label: LocalizedText
    badge: Optional[str] = None
    detail: LocalizedText
    is_answer_step: bool = False


class VisualMapNode(BaseModel):
    label: LocalizedText
    detail: LocalizedText
    is_key: bool = False


class VisualCheckItem(BaseModel):
    label: LocalizedText
    is_valid: bool = False
    reason: LocalizedText


class VisualMarkerItem(BaseModel):
    label: LocalizedText
    position: float = 50.0
    value_text: str = ""
    is_answer: bool = False
    detail: LocalizedText


class VisualSpec(BaseModel):
    template: Literal[
        "fraction_compare",
        "fraction_add",
        "mixed_number",
        "bar_breakdown",
        "process_transfer",
        "concept_compare",
        "sequence_flow",
        "concept_map",
        "answer_proof",
        "timeline_axis",
    ]
    title: LocalizedText
    caption: LocalizedText
    left_numerator: Optional[int] = None
    left_denominator: Optional[int] = None
    right_numerator: Optional[int] = None
    right_denominator: Optional[int] = None
    add_a_num: Optional[int] = None
    add_a_den: Optional[int] = None
    add_b_num: Optional[int] = None
    add_b_den: Optional[int] = None
    common_denominator: Optional[int] = None
    result_num: Optional[int] = None
    whole_units: Optional[int] = None
    part_numerator: Optional[int] = None
    part_denominator: Optional[int] = None
    unit_name: Optional[LocalizedText] = None
    bars: list[VisualBarItem] = Field(default_factory=list)
    from_node: Optional[LocalizedText] = None
    to_node: Optional[LocalizedText] = None
    transfer_label: Optional[LocalizedText] = None
    steps: list[LocalizedText] = Field(default_factory=list)
    left_title: Optional[LocalizedText] = None
    right_title: Optional[LocalizedText] = None
    compare_rows: list[VisualCompareRow] = Field(default_factory=list)
    verdict: Optional[LocalizedText] = None
    nodes: list[VisualStageNode] = Field(default_factory=list)
    is_cycle: bool = False
    center_label: Optional[LocalizedText] = None
    map_nodes: list[VisualMapNode] = Field(default_factory=list)
    rule_text: Optional[LocalizedText] = None
    checks: list[VisualCheckItem] = Field(default_factory=list)
    axis_min_label: Optional[LocalizedText] = None
    axis_max_label: Optional[LocalizedText] = None
    markers: list[VisualMarkerItem] = Field(default_factory=list)


class SessionStartRequest(BaseModel):
    student_id: str
    phase: Literal["pre", "post"]
    language: LanguageCode = "en"
    syllabus_file: Optional[str] = None
    classroom_id: Optional[str] = None


class AnswerRequest(BaseModel):
    session_id: int
    question_id: int
    chosen_option_index: int = Field(ge=0, le=3)
    hints_used: int = Field(default=0, ge=0)
    is_adaptive: bool = False


class TutorExplainRequest(BaseModel):
    student_id: str
    question_id: Optional[int] = None
    misconception_id: str
    language: LanguageCode = "en"
    syllabus_file: Optional[str] = None
    source_filename: Optional[str] = None
    chunk_id: Optional[int] = None
    context_text: Optional[str] = None
    classroom_id: Optional[str] = None
    chosen_option_index: Optional[int] = Field(default=None, ge=0, le=3)


class TutorExplainResponse(BaseModel):
    explanation: str
    citation: str
    chunk_id: Optional[int] = None
    route: str
    latency_ms: int
    cache_hit: bool
    visual_spec: Optional[VisualSpec] = None


class TutorFollowupRequest(BaseModel):
    student_id: str
    session_id: Optional[int] = None
    question_id: int
    user_message: str = Field(min_length=1, max_length=1000)
    chosen_option_index: Optional[int] = Field(default=None, ge=0, le=3)
    misconception_id: Optional[str] = None
    language: LanguageCode = "en"
    source_filename: Optional[str] = None
    classroom_id: Optional[str] = None
    history: list[dict[str, str]] = Field(default_factory=list)


class TutorFollowupResponse(BaseModel):
    reply: str
    citation: str
    route: str
    latency_ms: int
    suggested_followups: list[str]
    visual_spec: Optional[VisualSpec] = None


class WorksheetDraftRequest(BaseModel):
    topic: str = "Class 6 Mathematics - Fractions"
    language: LanguageCode = "en"
    target_misconception: Optional[str] = None
    classroom_id: Optional[str] = None


class ApproveRequest(BaseModel):
    target_type: Literal["explanation", "worksheet"]
    target_id: int
    action: Literal["approved", "rejected", "edited"]
    edited_text: Optional[str] = None
    teacher_note: str = ""


class StudentAskRequest(BaseModel):
    student_id: str = "student"
    syllabus_file: str
    question: str = Field(min_length=2, max_length=1000)
    language: LanguageCode = "en"
    chunk_id: Optional[int] = None
    context_text: Optional[str] = None
    classroom_id: Optional[str] = None


class RegenerateQuestionsRequest(BaseModel):
    syllabus_file: str = Field(min_length=1, max_length=240)
    num_questions: int = Field(default=6, ge=1, le=25)
    classroom_id: Optional[str] = None
    topic: Optional[str] = None
    chapter: Optional[str] = None


class TeacherQuestionCreateRequest(BaseModel):
    syllabus_file: str = Field(min_length=1, max_length=240)
    classroom_id: Optional[str] = None
    phase: Literal["pre", "post"] = "pre"
    tier: Literal["Easy", "Medium", "Hard"] = "Easy"
    concept_id: str = Field(default="custom_concept", max_length=60)
    text_en: str = Field(min_length=3, max_length=600)
    options: list[str] = Field(min_length=2, max_length=4)
    correct_index: int = Field(default=0, ge=0, le=3)
    misconception_tag: str = Field(default="M1", max_length=10)


class TeacherQuestionUpdateRequest(BaseModel):
    classroom_id: Optional[str] = None
    phase: Optional[Literal["pre", "post"]] = None
    tier: Optional[Literal["Easy", "Medium", "Hard"]] = None
    concept_id: Optional[str] = Field(default=None, max_length=60)
    text_en: Optional[str] = Field(default=None, min_length=3, max_length=600)
    options: Optional[list[str]] = None
    correct_index: Optional[int] = Field(default=None, ge=0, le=3)
    misconception_tag: Optional[str] = Field(default=None, max_length=10)


class StudentAskResponse(BaseModel):
    answer: str
    citation: str
    syllabus_file: str
    language: LanguageCode
    route: str
    latency_ms: int
    visual_spec: Optional[VisualSpec] = None


class VoiceTranscribeResponse(BaseModel):
    available: bool
    text: str
    language: LanguageCode
    route: str
    latency_ms: int
    message: str = ""


class VoiceSpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    language: LanguageCode = "en"
    student_id: Optional[str] = None