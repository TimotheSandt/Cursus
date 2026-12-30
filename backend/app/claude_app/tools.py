"""Outils du connecteur Cursus, tels que l'app d'IA de l'élève les voit.

Chaque outil ne touche qu'aux cours du compte connecté dont l'écriture a été confiée à son app.
Le texte rendu dit clairement ce qui est demandé et d'où ça vient ; les données de l'élève
et de ses documents y sont présentées comme des données, comme dans toute consigne de Cursus.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.ai.base import AIError
from app.ai.roles import AISet
from app.ai.routes import _ai_set, course_ai
from app.claude_app import oauth, writing
from app.claude_app.desk import KINDS, Brief, Seat, desk
from app.config import Settings
from app.courses import service
from app.models import Course, User

SessionFactory = Callable[[], Session]
# Attente d'une consigne par appel : sous la limite de Cloudflare (100 s) devant le site.
WAIT = 45.0
# Longueur d'une réponse : Codex coupe vers 10 000 jetons, Gemini CLI à 40 000 caractères.
MAX_CHARS = 28_000

INSTRUCTIONS = (
    "Cursus est la plateforme de cours de l'utilisateur. Il y crée un cours sur le site, puis te "
    "demande ici de l'écrire. Déroulé : `mes_cours`, puis `voir_cours` ; s'il ne l'a pas déjà dit, "
    "demande-lui en une question courte combien de leçons écrire maintenant (et, si le plan n'est "
    "pas fait, ce qu'il attend du cours) ; puis `commencer`. Cursus donne alors une consigne à la "
    "fois (plan, leçon, test, relecture), parfois en plusieurs parties à lire toutes d'abord : "
    "écris le contenu demandé et envoie-le avec `rendre`, qui le vérifie et donne la consigne "
    "suivante, jusqu'à la fin. N'affiche pas le contenu des "
    "leçons dans la discussion : l'utilisateur les lit sur Cursus. Une leçon demande de "
    "l'exactitude et du soin : prends le temps de vérifier calculs, réponses et faits. En "
    "relecture, juge ton propre travail comme celui d'un autre, sans complaisance."
)


class ToolError(Exception):
    """Refus expliqué à l'app (et par elle à l'élève)."""


@dataclass(frozen=True)
class Caller:
    factory: SessionFactory
    settings: Settings
    user_id: int
    # App qui appelle : « Claude », « Codex »…
    app: str


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class CourseArgs(_Args):
    cours_id: int = Field(description="Numéro du cours (donné par mes_cours).")


class StartArgs(CourseArgs):
    lecons: int = Field(
        default=0,
        ge=0,
        le=writing.MAX_LESSONS,
        description="Nombre de leçons à écrire maintenant, choisi par l'utilisateur. Le test "
        "d'une section suit sa dernière leçon, en plus. 0 : seulement le plan.",
    )
    attentes: str | None = Field(
        default=None,
        max_length=3000,
        description="Ce que l'utilisateur attend du cours, résumé de votre discussion. Sert au "
        "plan et à chaque leçon ; remplace les attentes déjà notées. À donner avant le plan.",
    )
    niveau_id: int | None = Field(
        default=None, description="Commencer à ce niveau plutôt que là où en est l'utilisateur."
    )
    lecon_id: int | None = Field(
        default=None,
        description="Écrire seulement cette étape ; si elle existe déjà, elle est réécrite.",
    )
    remarque: str | None = Field(
        default=None,
        max_length=2000,
        description="Avec lecon_id : ce que l'utilisateur veut changer dans la leçon.",
    )


class SubmitArgs(_Args):
    consigne: str = Field(description="Code de la consigne à laquelle ce contenu répond.")
    contenu: dict[str, Any] | str = Field(
        description="L'objet JSON demandé par la consigne, complet."
    )


class CurrentArgs(CourseArgs):
    complete: bool = Field(
        default=False,
        description="true : redonner aussi les règles et le format en entier.",
    )
    partie: int = Field(
        default=1, ge=1, description="Morceau à lire, quand la consigne en annonce plusieurs."
    )


def _course(session: Session, user_id: int, course_id: int) -> Course:
    course = service.get_course(session, user_id, course_id)
    if course is None or course.user_id != user_id:
        raise ToolError("Ce cours n'existe pas dans ce compte Cursus.")
    if not service.is_claude(course):
        raise ToolError(
            "L'écriture de ce cours n'est pas confiée à une app d'IA. L'utilisateur peut le "
            "changer sur la page du cours, dans Cursus."
        )
    if course.visibility == "public":
        raise ToolError("Ce cours est dans le catalogue public : il ne peut plus être modifié.")
    return course


def _link(settings: Settings, course_id: int) -> str:
    return f"{oauth.web_url(settings)}/courses/{course_id}"


def _state(course: Course) -> str:
    if desk.running(course.id):
        return "écriture en cours"
    if course.status != "ready":
        return "plan à écrire"
    lessons = [le for lv in service.core_levels(course) for le in service.level_lessons(lv)]
    if service.is_chapters(course):
        missing = sum(1 for lv in service.core_levels(course) if lv.status != "ready")
        return f"{missing} chapitre(s) à préparer" if missing else "plan prêt"
    written = sum(1 for le in lessons if le.blocks is not None)
    todo = sum(1 for lv in service.core_levels(course) if lv.status != "ready")
    text = f"{written}/{len(lessons)} étapes écrites"
    return text + (f", {todo} niveau(x) pas encore planifié(s)" if todo else "")


async def my_courses(caller: Caller, _: NoArgs) -> str:
    with caller.factory() as session:
        mine = [
            c
            for c in service.list_courses(session, caller.user_id)
            if c.user_id == caller.user_id and service.is_claude(c)
        ]
        if not mine:
            return (
                "Aucun cours n'est confié à une app d'IA dans ce compte. L'utilisateur doit "
                f"d'abord créer un cours sur {oauth.web_url(caller.settings)}/nouveau, en "
                "choisissant « Ton app d'IA »."
            )
        return "Cours à écrire ici (du plus récent au plus ancien) :\n" + "\n".join(
            f"- cours_id {c.id} : « {c.title or c.topic} » · {_state(c)}" for c in mine
        )


async def show_course(caller: Caller, args: CourseArgs) -> str:
    with caller.factory() as session:
        course = _course(session, caller.user_id, args.cours_id)
        progress = service.progress_of(session, caller.user_id, course)
        kind = (
            "cours en chapitres, à réviser avec l'assistant de Cursus (seul le plan s'écrit ici)"
            if service.is_chapters(course)
            else "parcours, des bases au niveau expert"
        )
        lines = [
            f"« {course.title or course.topic} » ({kind}) · {_state(course)}",
            f"Sujet : {course.topic}",
            f"Attentes de l'élève : {course.brief or 'aucune notée'}",
            f"Documents : {', '.join(d.filename for d in course.documents) or 'aucun'}",
        ]
        if course.error:
            lines.append(f"Dernier arrêt : {course.error}")
        if course.full_generation:
            lines.append("À la création, l'élève a demandé d'écrire tout le cours.")
        for level in course.levels:
            validated = service.validated_by(level, progress) is not None
            path = f", chemin {' › '.join(level.path)}" if level.path else ""
            lines.append(
                f"\nNiveau « {level.title} » (niveau_id {level.id}, {level.level}{path})"
                + (" · validé" if validated else "")
                + ("" if level.status == "ready" else " · plan à écrire")
            )
            for le in service.level_lessons(level):
                mark = "écrite" if le.blocks is not None else "à écrire"
                name = KINDS.get(le.kind, "leçon")
                lines.append(f"  - {name} « {le.title} » (lecon_id {le.id}) · {mark}")
        lines.append(f"\nPage du cours : {_link(caller.settings, course.id)}")
        return "\n".join(lines)


def _review_ai(session: Session, caller: Caller, user: User, course: Course) -> AISet | None:
    """IA du compte pour ce cours (sa relecture sert) ; None : aucune, l'app relira."""
    try:
        ai = _ai_set(session, caller.settings, user, caller.factory)
        if ai is None:
            return None
        return course_ai(ai, course.ai_options, session, caller.settings, user, caller.factory)
    except AIError:
        return None


async def begin(caller: Caller, args: StartArgs) -> str:
    seat = desk.of(caller.user_id, args.cours_id)
    if seat is not None and not seat.done:
        # Nouvelle discussion, ou reprise après une coupure : on redonne tout.
        seat.rules_sent.clear()
        note = (
            f"Une écriture est déjà en cours sur ce cours ({len(seat.written)} étape(s) écrite(s)) "
            ": voici où elle en est. Pour demander autre chose, `arreter` d'abord.\n\n"
        )
        return note + await _next(caller, seat)
    with caller.factory() as session:
        course = _course(session, caller.user_id, args.cours_id)
        user = session.get(User, caller.user_id)
        assert user is not None
        if args.niveau_id is not None and all(lv.id != args.niveau_id for lv in course.levels):
            raise ToolError("Ce niveau_id n'est pas dans ce cours (voir voir_cours).")
        if args.lecon_id is not None:
            lesson = next(
                (le for le in service.ordered_lessons(course) if le.id == args.lecon_id), None
            )
            if lesson is None:
                raise ToolError("Ce lecon_id n'est pas dans ce cours (voir voir_cours).")
            if service.is_chapters(course):
                raise ToolError("Un cours en chapitres se révise sur Cursus : rien ne s'écrit ici.")
            if lesson.kind == "exam":
                progress = service.progress_of(session, caller.user_id, course)
                if reason := service.lock_reason(lesson, progress):
                    raise ToolError(reason)
        if args.attentes and args.attentes.strip():
            course.brief = args.attentes.strip()
            session.commit()
        order = writing.Order(args.lecons, args.niveau_id, args.lecon_id, args.remarque)
        try:
            seat = writing.start(
                caller.factory,
                user,
                course,
                order,
                _review_ai(session, caller, user, course),
                caller.app,
            )
        except writing.Refused as exc:
            raise ToolError(str(exc)) from exc
    return await _next(caller, seat)


async def submit(caller: Caller, args: SubmitArgs) -> str:
    content = args.contenu
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except ValueError as exc:
            raise ToolError(f"`contenu` n'est pas un JSON valide ({exc}). Renvoie-le.") from exc
    seat = desk.by_brief(caller.user_id, args.consigne)
    if seat is None or not seat.submit(args.consigne, content):
        raise ToolError(
            "Cette consigne n'est plus attendue (déjà rendue, écriture arrêtée ou serveur "
            "redémarré) : ce contenu n'a pas été enregistré. Rappelle `commencer` ; si la même "
            "étape revient, tu peux rendre ce contenu avec le nouveau code."
        )
    return await _next(caller, seat)


async def current(caller: Caller, args: CurrentArgs) -> str:
    seat = desk.of(caller.user_id, args.cours_id)
    if seat is None:
        raise ToolError("Aucune écriture n'est en cours sur ce cours : utilise `commencer`.")
    # Morceaux de la consigne attendue, tels que déjà donnés : la redécouper changerait les suivants.
    known = seat.parts if seat.current and seat.parts_of == seat.current.id else []
    if args.partie > max(1, len(known)):
        raise ToolError("Cette partie n'existe pas (ou plus) : rappelle sans `partie`.")
    if len(known) > 1 and not args.complete:
        return known[args.partie - 1]
    if args.complete:
        seat.rules_sent.clear()
    return await _next(caller, seat)


async def stop(caller: Caller, args: CourseArgs) -> str:
    seat = desk.of(caller.user_id, args.cours_id)
    if seat is None or seat.done:
        return "Aucune écriture n'est en cours sur ce cours."
    seat.stop()
    return f"Écriture arrêtée. {_written(seat)}"


def _written(seat: Seat) -> str:
    if not seat.written:
        return "Aucune leçon écrite cette fois."
    return "Écrit cette fois : " + ", ".join(f"« {t} »" for t in seat.written) + "."


async def _next(caller: Caller, seat: Seat) -> str:
    brief = await seat.next(WAIT)
    if brief is not None:
        seat.parts, seat.parts_of = _split(_render(seat, brief), seat.course_id), brief.id
        return seat.parts[0]
    link = _link(caller.settings, seat.course_id)
    if seat.done:
        if seat.error:
            return (
                f"L'écriture s'est arrêtée : {seat.error}\n{_written(seat)}\n"
                f"Dis-le à l'utilisateur. Page du cours : {link}"
            )
        return (
            f"Terminé : tout ce qui était demandé est écrit et vérifié. {_written(seat)}\n"
            f"Dis-le à l'utilisateur en une ou deux phrases, avec le lien du cours : {link}"
        )
    return (
        f"Cursus travaille encore ({seat.doing}), par exemple parce qu'une autre IA relit. "
        f"Rappelle `consigne_en_cours` avec cours_id {seat.course_id}."
    )


def _split(text: str, course_id: int) -> list[str]:
    """Coupe une longue consigne, entre deux lignes si possible : Codex et Gemini CLI enlèvent le
    milieu d'une réponse d'outil trop longue, sans que l'élève le voie."""
    pieces: list[str] = []
    while len(text) > MAX_CHARS:
        cut = text.rfind("\n", MAX_CHARS // 2, MAX_CHARS)
        cut = cut + 1 if cut > 0 else MAX_CHARS
        pieces.append(text[:cut])
        text = text[cut:]
    pieces.append(text)
    total = len(pieces)
    return [
        (f"(partie {i} sur {total})\n" if i > 1 else "")
        + piece
        + (
            f"\n\nPARTIE {i} SUR {total} : avant d'écrire, lis la suite avec `consigne_en_cours`, "
            f"cours_id={course_id}, partie={i + 1}."
            if i < total
            else ""
        )
        for i, piece in enumerate(pieces, 1)
    ]


def _render(seat: Seat, brief: Brief) -> str:
    """Consigne donnée à l'app. Règles et format ne sont donnés qu'une fois par discussion."""
    name = KINDS.get(brief.kind, "contenu")
    parts = [f"CONSIGNE {brief.id} · {name} · {seat.doing}"]
    if brief.error is not None:
        parts.append(
            "Ta version précédente ne passe pas les contrôles de Cursus :\n"
            f"{brief.error}\nCorrige ces erreurs et renvoie l'objet complet."
        )
    known = brief.rules in seat.rules_sent
    if brief.error is None or not known:
        if known:
            parts.append(
                f"Mêmes règles et même format JSON que la dernière consigne « {name} » (si tu ne "
                "les as plus : `consigne_en_cours` avec complete=true)."
            )
        else:
            parts.append(f"<regles>\n{brief.system}\n</regles>")
            schema = json.dumps(brief.schema, ensure_ascii=False, separators=(",", ":"))
            parts.append(f"<format_json>\n{schema}\n</format_json>")
        parts.append(f"<demande>\n{brief.prompt}\n</demande>")
    seat.rules_sent.add(brief.rules)
    parts.append(
        f"Quand c'est prêt : `rendre` avec consigne=\"{brief.id}\" et contenu = l'objet JSON."
    )
    return "\n\n".join(parts)


def _schema(args: type[_Args]) -> dict[str, Any]:
    """Paramètres d'un outil. Pas `to_json_schema`, fait pour les sorties d'une IA : il ferme tout
    objet, et `contenu` (n'importe quel objet) serait refusé par une app stricte (Gemini CLI)."""
    schema = args.model_json_schema()
    schema.pop("title", None)
    for name, prop in schema.setdefault("properties", {}).items():
        prop.pop("title", None)
        if name == "contenu":
            prop["anyOf"][0]["additionalProperties"] = True
    return schema


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    args: type[_Args]
    run: Callable[[Caller, Any], Awaitable[str]]
    read_only: bool = False

    def spec(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": _schema(self.args),
            "annotations": {
                "title": self.title,
                "readOnlyHint": self.read_only,
                "destructiveHint": False,
                "openWorldHint": False,
            },
        }


TOOLS = {
    t.name: t
    for t in (
        Tool(
            "mes_cours",
            "Voir mes cours à écrire",
            "Liste les cours Cursus de l'utilisateur dont l'écriture est confiée à son app d'IA, "
            "avec leur avancement.",
            NoArgs,
            my_courses,
            read_only=True,
        ),
        Tool(
            "voir_cours",
            "Voir un cours",
            "Montre un cours : sujet, attentes de l'utilisateur, plan, étapes écrites ou à écrire.",
            CourseArgs,
            show_course,
            read_only=True,
        ),
        Tool(
            "commencer",
            "Commencer à écrire",
            "Lance l'écriture d'un cours (le plan s'il manque, puis le nombre de leçons choisi par "
            "l'utilisateur) et renvoie la première consigne à remplir. Peut réécrire une leçon "
            "précise.",
            StartArgs,
            begin,
        ),
        Tool(
            "rendre",
            "Envoyer le contenu écrit",
            "Envoie à Cursus le contenu demandé par une consigne. Cursus le vérifie, l'enregistre "
            "dans le cours et renvoie la consigne suivante, ce qu'il faut corriger, ou la fin.",
            SubmitArgs,
            submit,
        ),
        Tool(
            "consigne_en_cours",
            "Reprendre la consigne en cours",
            "Redonne la consigne à remplir pour un cours en cours d'écriture, ou dit où en est "
            "Cursus.",
            CurrentArgs,
            current,
            read_only=True,
        ),
        Tool(
            "arreter",
            "Arrêter l'écriture",
            "Arrête l'écriture en cours d'un cours. Ce qui est déjà écrit est gardé.",
            CourseArgs,
            stop,
        ),
    )
}


async def call(caller: Caller, name: str, arguments: dict[str, Any]) -> str:
    """Appelle un outil ; ToolError si la demande est refusée."""
    tool = TOOLS.get(name)
    if tool is None:
        raise ToolError(f"Outil inconnu : {name}")
    try:
        args = tool.args.model_validate(arguments)
    except ValidationError as exc:
        raise ToolError(f"Paramètres invalides : {exc}") from exc
    return await tool.run(caller, args)


__all__ = ["INSTRUCTIONS", "TOOLS", "Caller", "ToolError", "call"]
