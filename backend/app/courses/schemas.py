"""Schémas d'entrée / sortie de l'API des cours."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Level = Literal["debutant", "intermediaire", "avance"]


class CourseCreate(BaseModel):
    topic: str = Field(min_length=2, max_length=300)
    level: Level = "debutant"
    document_ids: list[int] = []


class DocumentRef(BaseModel):
    id: int
    filename: str


class Source(BaseModel):
    document_id: int
    filename: str
    page: int | None
    excerpt: str


class LessonSummary(BaseModel):
    id: int
    title: str
    summary: str
    generated: bool
    completed: bool


class ModuleOut(BaseModel):
    id: int
    title: str
    objectives: list[str]
    lessons: list[LessonSummary]


class CourseSummary(BaseModel):
    id: int
    title: str
    topic: str
    level: Level
    description: str
    created_at: datetime
    lessons_total: int
    lessons_completed: int
    next_lesson_id: int | None


class CourseOut(CourseSummary):
    provider: str
    documents: list[DocumentRef]
    modules: list[ModuleOut]


class LessonOut(BaseModel):
    id: int
    course_id: int
    course_title: str
    module_title: str
    title: str
    summary: str
    blocks: list[dict[str, Any]] | None
    sources: list[Source]
    completed: bool
    score_correct: int | None
    score_total: int | None
    previous_lesson_id: int | None
    next_lesson_id: int | None


class ProgressIn(BaseModel):
    correct: int = Field(ge=0)
    total: int = Field(ge=0)


class ProviderOut(BaseModel):
    name: str
    label: str
    configured: bool
    model: str


class SettingsOut(BaseModel):
    provider: str
    providers: list[ProviderOut]


class SettingsIn(BaseModel):
    provider: str
