"""Réponses du tuteur, appuyées sur la leçon en cours et les documents du cours."""

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.ai.base import Provider, generate
from app.documents import service as documents
from app.models import Course, Lesson

SYSTEM = """Tu es le tuteur de Cursus : bienveillant, précis, en français.
- Réponds à la question de l'élève de façon courte et claire (Markdown, formules en $...$).
- Si c'est utile, guide-le par une question plutôt que de tout donner (méthode socratique),
  surtout s'il demande la réponse d'un exercice.
- Appuie-toi d'abord sur les extraits de documents [S1], [S2]… quand ils sont fournis et cite
  ceux que tu utilises entre crochets. Si les documents ne répondent pas, dis-le puis réponds
  avec tes connaissances.
- N'invente pas de source et ne cite que des extraits fournis."""


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatAnswer(BaseModel):
    answer: str = Field(description="Réponse en Markdown.")
    used_sources: list[int] = Field(description="Numéros des extraits cités, ex. [1, 3].")

    @model_validator(mode="after")
    def _check(self) -> "ChatAnswer":
        if not self.answer.strip():
            raise ValueError("réponse vide")
        return self


def blocks_text(blocks: list[dict[str, Any]] | None) -> str:
    """Version texte d'une leçon, pour que l'IA sache ce que l'élève a sous les yeux."""
    lines: list[str] = []
    for block in blocks or []:
        kind = block.get("type")
        if kind == "text":
            lines.append(block["markdown"])
        elif kind == "math":
            lines.append(f"Formule : {block['latex']}")
        elif kind == "quiz":
            lines.append(
                f"QCM : {block['question']} (réponse : {block['choices'][block['correct_index']]})"
            )
        elif kind in {"numeric", "fill_blank", "ordering"}:
            lines.append(f"Exercice : {block['prompt']}")
        elif kind in {"function_plot", "scene3d", "simulation", "sandbox"}:
            lines.append(f"Élément interactif : {block['title']}")
    return "\n".join(lines)


async def answer(
    session: Session,
    provider: Provider,
    messages: list[ChatMessage],
    course: Course | None,
    lesson: Lesson | None,
) -> tuple[str, list[dict[str, Any]]]:
    question = messages[-1].content
    context: list[str] = []
    if course:
        context.append(f"Cours : {course.title} — {course.description}")
    if lesson:
        context.append(f"Leçon en cours : {lesson.title}\n{blocks_text(lesson.blocks)}")

    passages = []
    if course and course.documents:
        query = f"{question} {lesson.title if lesson else ''}"
        passages = documents.search(session, [d.id for d in course.documents], query, k=5)
    if passages:
        context.append(
            f"Extraits des documents de l'élève :\n{documents.format_passages(passages)}"
        )

    history = "\n".join(
        f"{'Élève' if m.role == 'user' else 'Tuteur'} : {m.content}" for m in messages[-11:-1]
    )
    prompt = "\n\n".join(
        [
            *context,
            f"Conversation précédente :\n{history}" if history else "",
            f"Question : {question}",
        ]
    ).strip()

    result = await generate(provider, SYSTEM, prompt, ChatAnswer)
    used = sorted({i for i in result.used_sources if 1 <= i <= len(passages)})
    sources = [{"ref": i, **passages[i - 1].source()} for i in used]
    return result.answer, sources
