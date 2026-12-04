from typing import Literal, Optional
from pydantic import BaseModel, Field

LanguageCode = Literal["en", "hi", "kn"]


class LocalizedText(BaseModel):
    en: str
    hi: str = ""
    kn: str = ""


class VisualBarItem(BaseModel):
    label: LocalizedText
    value: float
    unit: str = "%"
    color: Optional[str] = None


class VisualSpec(BaseModel):
    template: Literal[
        "fraction_compare",
        "fraction_add",
        "mixed_number",
        "bar_breakdown",
        "process_transfer",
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


class SessionStartRequest(BaseModel):
    student_id: str
    phase: Literal["pre", "post"]
    language: LanguageCode = "en"
    syllabus_file: Optional[str] = None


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