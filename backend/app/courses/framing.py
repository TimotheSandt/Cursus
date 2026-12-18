"""Cadrage avant la création d'un cours : une courte discussion avec l'IA pour préciser ce que
l'élève veut apprendre, puis un résumé (modifiable) transmis au plan et aux leçons.

Sans état côté serveur : le navigateur renvoie toute la discussion à chaque tour.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.ai.base import AIError, Provider, generate
from app.courses.schemas import LEVEL_ORDER, Level
from app.usage import meter

MAX_QUESTIONS = 5

SYSTEM = f"""Tu aides un élève à préciser le cours qu'il veut créer sur Cursus, avant que le
cours soit écrit. Tu parles français, avec chaleur et concision.

Ton but : comprendre en peu d'échanges
- pourquoi il veut apprendre ce sujet (examen, métier, projet, curiosité…) ;
- ce qu'il sait déjà (pour choisir le niveau de départ) et jusqu'où il veut aller ;
- les parties du sujet qui l'intéressent le plus, et celles à laisser de côté (un sujet large
  doit être resserré) ;
- s'il préfère la théorie, la pratique, les exemples concrets, les maths…

Règles :
- Une seule question à la fois, courte. Propose 2 à 4 réponses possibles quand c'est utile
  (l'élève peut aussi répondre librement).
- Au plus {MAX_QUESTIONS} questions en tout. Dès que tu en sais assez, ou si l'élève demande
  de terminer, mets `ready` à true.
- Quand `ready` est true : `reply` annonce le résumé en une phrase, et `brief` résume en
  français, en 3 à 8 puces courtes, ce que le cours doit couvrir, éviter et privilégier.
  Propose aussi le niveau de départ et d'arrivée (`level`, `level_end`) parmi
  {", ".join(LEVEL_ORDER)} si la discussion permet d'en juger (sinon laisse-les vides).
- Tant que `ready` est false, `brief` reste vide."""


class FramingMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class FramingIn(BaseModel):
    topic: str = Field(min_length=2, max_length=300)
    messages: list[FramingMessage] = Field(default_factory=list, max_length=30)
    # L'élève veut le résumé maintenant (bouton « Terminer »).
    finish: bool = False


class FramingTurn(BaseModel):
    reply: str = Field(description="Message à l'élève (question, ou annonce du résumé).")
    choices: list[str] = Field(
        default_factory=list, description="2 à 4 réponses possibles proposées, ou vide."
    )
    ready: bool = Field(description="true quand le résumé est prêt.")
    brief: str | None = Field(default=None, description="Résumé en puces si ready, sinon null.")
    level: Level | None = None
    level_end: Level | None = None

    @model_validator(mode="after")
    def _check(self) -> "FramingTurn":
        if not self.reply.strip():
            raise ValueError("message vide")
        if self.ready and not (self.brief or "").strip():
            raise ValueError("résumé manquant alors que ready est true")
        return self


async def turn(provider: Provider, body: FramingIn) -> FramingTurn:
    asked = sum(m.role == "assistant" for m in body.messages)
    history = "\n".join(
        f"{'Élève' if m.role == 'user' else 'Toi'} : {m.content}" for m in body.messages
    )
    must_finish = body.finish or asked >= MAX_QUESTIONS
    prompt = (
        f"Sujet du cours voulu : {body.topic}\n\n"
        f"Discussion jusqu'ici :\n{history or '(pas encore commencée : pose ta première question)'}"
        + (
            "\n\nTermine maintenant : `ready` à true, avec le résumé de ce que tu sais."
            if must_finish
            else ""
        )
    )
    with meter.context(purpose="framing"):
        result = await generate(provider, SYSTEM, prompt, FramingTurn)
    if must_finish and not result.ready:
        raise AIError("L'IA n'a pas donné de résumé : réessaie ou crée le cours sans cadrage.")
    result.choices = [c.strip() for c in result.choices if c.strip()][:4]
    if not result.ready:
        result.brief, result.level, result.level_end = None, None, None
    elif (
        result.level
        and result.level_end
        and LEVEL_ORDER.index(result.level_end) < LEVEL_ORDER.index(result.level)
    ):
        result.level_end = result.level
    return result
