from typing import Literal, Optional
from pydantic import BaseModel, Field


class SessionStartRequest(BaseModel):
    student_id: str
    phase: Literal["pre", "post"]
    language: Literal["en", "hi"] = "en"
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
    language: Literal["en", "hi"] = "en"
    syllabus_file: Optional[str] = None


class WorksheetDraftRequest(BaseModel):
    topic: str = "Class 6 Mathematics - Fractions"
    language: Literal["en", "hi"] = "en"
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
    language: Literal["en", "hi", "kn"] = "en"