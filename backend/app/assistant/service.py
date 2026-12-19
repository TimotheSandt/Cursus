"""Assistant global : aide sur tout l'apprentissage du compte, pas sur une seule leçon.

Il connaît le profil (préférences, compétences, difficultés), la progression dans chaque cours,
les tests réussis ou ratés et l'avis porté sur ses suggestions. Il peut faire un bilan,
pointer ce qui résiste, proposer des sujets ou une méthode. Ce qu'il apprend de durable sur
l'élève est gardé en mémoire (notes « assistant », visibles et supprimables dans le profil).
"""

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.base import Provider, generate
from app.models import AssistantMessage, MemoryNote
from app.profile import service as profile
from app.usage import meter

HISTORY = 20

SYSTEM = """Tu es l'assistant d'apprentissage personnel de Cursus, une plateforme de cours
interactifs générés par IA. Tu parles en français, tu tutoies l'élève, tu es chaleureux,
honnête et concret (Markdown court, formules en $...$).

Tu connais son profil et sa progression (fournis plus bas). Tu peux :
- faire le bilan de ses capacités : ce qu'il maîtrise, ce qui progresse, ce qui résiste, en
  t'appuyant sur ses résultats réels (cite les cours et les scores) ;
- repérer où il a du mal à apprendre et proposer une façon de s'y prendre ;
- suggérer quoi apprendre ensuite (sujets précis, avec le niveau conseillé), en lien avec ce
  qu'il sait et ce qu'il aime ; il peut créer ces cours dans Cursus ;
- répondre à toute question sur son apprentissage, l'encourager sans flatter.
N'invente pas de résultat : si une donnée manque, dis-le.

`remember` : ce que tu viens d'apprendre de DURABLE sur l'élève et qui n'est pas déjà dans son
profil : une préférence d'apprentissage (« preference »), une compétence acquise (« skill »)
ou une difficulté (« difficulty »), en une phrase autonome, avec le domaine si utile. Seulement
ce qu'il dit lui-même ou ce que ses résultats montrent nettement ; sinon une liste vide."""


class Remember(BaseModel):
    kind: Literal["preference", "skill", "difficulty"]
    text: str = Field(min_length=2, max_length=400)
    domain: str | None = Field(default=None, max_length=100)


class AssistantAnswer(BaseModel):
    answer: str = Field(description="Réponse en Markdown.")
    remember: list[Remember] = Field(max_length=5)

    @model_validator(mode="after")
    def _check(self) -> "AssistantAnswer":
        if not self.answer.strip():
            raise ValueError("réponse vide")
        return self


def _of(user_id: int, course_id: int | None) -> Any:
    """Messages d'un compte : la discussion globale (sans cours) ou celle d'un cours."""
    course = (
        AssistantMessage.course_id.is_(None)
        if course_id is None
        else AssistantMessage.course_id == course_id
    )
    return (AssistantMessage.user_id == user_id) & course


def history(
    session: Session, user_id: int, limit: int = 200, course_id: int | None = None
) -> list[AssistantMessage]:
    stmt = (
        select(AssistantMessage)
        .where(_of(user_id, course_id))
        .order_by(AssistantMessage.id.desc())
        .limit(limit)
    )
    return list(reversed(list(session.scalars(stmt))))


def clear(session: Session, user_id: int, course_id: int | None = None) -> None:
    session.execute(delete(AssistantMessage).where(_of(user_id, course_id)))
    session.commit()


def save_course_exchange(
    session: Session, user_id: int, course_id: int, question: str, answer: str
) -> None:
    """Garde une question et sa réponse dans la discussion du cours."""
    for role, content in (("user", question), ("assistant", answer)):
        session.add(
            AssistantMessage(user_id=user_id, course_id=course_id, role=role, content=content)
        )
    session.commit()


async def ask(
    session: Session, provider: Provider, user_id: int, question: str
) -> tuple[AssistantMessage, list[MemoryNote]]:
    """Répond à l'élève ; enregistre la question, la réponse et ce qui est à retenir."""
    previous = history(session, user_id, HISTORY)
    talk = "\n".join(
        f"{'Élève' if m.role == 'user' else 'Assistant'} : {m.content}" for m in previous
    )
    recent = profile.suggestions_of(session, user_id, limit=10)
    suggestions = "\n".join(
        f"- ({'contenu' if s.kind == 'content' else 'pédagogie'}, {s.status}) {s.text}"
        for s in recent
    )
    prompt = "\n\n".join(
        part
        for part in (
            f"Profil de l'élève :\n{profile.profile_text(session, user_id)}",
            f"Ses dernières suggestions et leur verdict :\n{suggestions}" if suggestions else "",
            f"Conversation précédente :\n{talk}" if talk else "",
            f"Message de l'élève : {question}",
        )
        if part
    )
    with meter.context(purpose="assistant"):
        result = await generate(provider, SYSTEM, prompt, AssistantAnswer)

    session.add(AssistantMessage(user_id=user_id, role="user", content=question))
    reply = AssistantMessage(user_id=user_id, role="assistant", content=result.answer.strip())
    session.add(reply)
    session.commit()
    remembered = [
        note
        for item in result.remember
        if (
            note := profile.remember_unique(
                session, user_id, item.kind, item.text, item.domain, "assistant"
            )
        )
        is not None
    ]
    return reply, remembered
