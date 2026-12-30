"""Sujets populaires du jour et du mois (CUL-16).

Un sujet tapé par un élève n'est dit populaire que si plusieurs comptes ont fini une partie
dessus : seul, il dirait ce que quelqu'un a joué. Aucun nombre de joueurs n'est donné. Quand il
y a peu de parties, des sujets choisis d'avance (`IDEAS`) complètent, sans être dits populaires.
"""

import hashlib
from collections.abc import Iterable
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.culture import rules
from app.culture.schemas import PopularOut, SubjectOut
from app.culture.subjects import Bank, Tree, key_of
from app.models import TriviaQuestion, TriviaQuestionSubject, TriviaQuiz

# Comptes différents qu'il faut pour qu'un sujet soit populaire.
MIN_PLAYERS = 2
# « Du mois » : jours glissants, pour ne pas repartir de zéro le 1er.
MONTH_DAYS = 30
MAX_TODAY = 6
MAX_MONTH = 6
# Les idées complètent jusqu'à ce nombre de sujets en tout.
FILL = 6

# Idées de sujets, avec leur thème (voir themes.py).
IDEAS: tuple[tuple[str, str], ...] = (
    ("La Rome antique", "histoire"),
    ("Les Vikings", "histoire"),
    ("L'Égypte des pharaons", "histoire"),
    ("La Révolution française", "histoire"),
    ("Les grandes explorations", "histoire"),
    ("Les capitales du monde", "geographie"),
    ("Les volcans", "geographie"),
    ("Les déserts", "geographie"),
    ("Les plus hautes montagnes", "geographie"),
    ("Les drapeaux du monde", "geographie"),
    ("Le système solaire", "sciences"),
    ("Le corps humain", "sciences"),
    ("La conquête spatiale", "sciences"),
    ("Les grandes inventions", "sciences"),
    ("Les dinosaures", "nature"),
    ("Les animaux des abysses", "nature"),
    ("Les oiseaux", "nature"),
    ("Les records du monde animal", "nature"),
    ("Les impressionnistes", "arts"),
    ("La mythologie grecque", "arts"),
    ("Les romans classiques", "arts"),
    ("Les monuments célèbres", "arts"),
    ("Le Studio Ghibli", "ecrans"),
    ("Les films de science-fiction", "ecrans"),
    ("L'histoire du cinéma", "ecrans"),
    ("Les instruments de musique", "musique"),
    ("L'histoire du rock", "musique"),
    ("Le jazz", "musique"),
    ("Les Jeux olympiques", "sport"),
    ("Le Tour de France", "sport"),
    ("La Coupe du monde de football", "sport"),
    ("L'histoire de la monnaie", "societe"),
    ("La cuisine du monde", "societe"),
    ("L'histoire d'Internet", "societe"),
    ("Les expressions françaises", "langue"),
    ("L'origine des mots", "langue"),
)


def rank(plays: Iterable[tuple[str, int, int]]) -> list[str]:
    """Clés des sujets populaires, d'après des parties finies (sujet, compte, nombre) : le plus
    de comptes différents d'abord, puis le plus de parties. Rejouer seul ne suffit jamais."""
    players: dict[str, set[int]] = {}
    games: dict[str, int] = {}
    for subject, user_id, count in plays:
        key = rules.normalize(subject)[:120]
        if key:
            players.setdefault(key, set()).add(user_id)
            games[key] = games.get(key, 0) + count
    found = [k for k, who in players.items() if len(who) >= MIN_PLAYERS]
    return sorted(found, key=lambda k: (-len(players[k]), -games[k], k))


def visible(session: Session, bank: Bank, user_id: int) -> set[str]:
    """Sujets que le compte peut voir : tous, sauf les personnels des autres. Un sujet que l'IA
    n'a pas encore rangé n'a pas été jugé : il faut que plusieurs comptes l'aient fini, ou qu'il
    soit choisi d'avance (`IDEAS`). Les siens (joués, écrits ou repris pour lui), toujours."""
    tree = bank.tree
    mine = {
        *session.scalars(
            select(TriviaQuiz.subject)
            .where(TriviaQuiz.user_id == user_id, TriviaQuiz.subject != "")
            .distinct()
        ),
        *session.scalars(
            select(TriviaQuestion.subject_key)
            .where(TriviaQuestion.created_by == user_id, TriviaQuestion.subject_key != "")
            .distinct()
        ),
        *session.scalars(
            select(TriviaQuestionSubject.subject_key)
            .where(TriviaQuestionSubject.created_by == user_id)
            .distinct()
        ),
    }
    own = {tree.canonical(key_of(s)) for s in mine}
    shared = {
        *rank(_plays(session, tree)),
        *(tree.canonical(key_of(subject)) for subject, _ in IDEAS),
    }
    out = set()
    for key in bank.keys():
        row = tree.get(key)
        if key in own or (not row.personal if row is not None else key in shared):
            out.add(key)
    return out


def ideas_of(day: str) -> list[tuple[str, str]]:
    """Idées dans l'ordre du jour : le même pour tous, différent chaque jour."""
    return sorted(IDEAS, key=lambda i: hashlib.sha256(f"{day}:{i[0]}".encode()).hexdigest())


def _plays(
    session: Session, tree: Tree, since: str = "", until: str | None = None
) -> list[tuple[str, int, int]]:
    """Parties finies sur un sujet précis (sa clé, sous son nom actuel), seul ou en salon."""
    stmt = (
        select(TriviaQuiz.subject, TriviaQuiz.user_id, func.count())
        .where(
            TriviaQuiz.kind.in_(("subject", "room")),
            TriviaQuiz.subject != "",
            TriviaQuiz.finished_at.is_not(None),
            TriviaQuiz.day >= since,
        )
        .group_by(TriviaQuiz.subject, TriviaQuiz.user_id)
    )
    if until is not None:
        stmt = stmt.where(TriviaQuiz.day <= until)
    return [
        (tree.canonical(key_of(subject)), uid, int(n)) for subject, uid, n in session.execute(stmt)
    ]


def popular(
    session: Session, today: date, subjects: dict[str, SubjectOut], has_ai: bool
) -> PopularOut:
    """Sujets à mettre en avant. `subjects` : sujets de la banque vus par le compte, par clé.
    Sans IA, seuls ceux qu'il peut jouer tout de suite (assez de questions jamais vues)."""
    tree = Tree(session)
    day = today.isoformat()
    since = (today - timedelta(days=MONTH_DAYS - 1)).isoformat()

    def shown(keys: list[str]) -> list[SubjectOut]:
        # Un sujet dont les questions ont été retirées (signalements) n'est plus proposé.
        found = [subjects[k] for k in keys if k in subjects]
        return [
            s
            for s in found
            if s.questions >= rules.QUIZ_SIZE and (has_ai or s.unseen >= rules.QUIZ_SIZE)
        ]

    of_day = shown(rank(_plays(session, tree, day, day)))[:MAX_TODAY]
    taken = {key_of(s.subject) for s in of_day}
    # Déjà montré « aujourd'hui » : pas répété « ce mois-ci ».
    of_month = [
        s for s in shown(rank(_plays(session, tree, since))) if key_of(s.subject) not in taken
    ][:MAX_MONTH]
    taken |= {key_of(s.subject) for s in of_month}

    ideas: list[SubjectOut] = []
    for subject, theme in ideas_of(day):
        if len(of_day) + len(of_month) + len(ideas) >= FILL:
            break
        key = tree.canonical(key_of(subject))
        known = subjects.get(key)
        idea = known or SubjectOut(subject=subject, theme=theme, questions=0, unseen=0)
        if key in taken or not (has_ai or idea.unseen >= rules.QUIZ_SIZE):
            continue
        ideas.append(idea)
    return PopularOut(today=of_day, month=of_month, ideas=ideas)
