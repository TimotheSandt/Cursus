"""Import d'un compte depuis la base d'une autre instance (DEP-14), sans rien perdre d'ici.

Sert à reprendre sur la prod ce qu'on a fait sur la staging. Lancé par
`deploy/importer-instance.sh`, qui restaure une copie de l'autre base à côté de celle-ci et la
met au même schéma ; ce module lit cette copie et ajoute ce qui manque ici.

Règles :
- seul le compte demandé est importé, dans un compte qui existe déjà ici ;
- rien n'est supprimé, et les données des autres comptes ne changent pas ;
- quand le compte a la même chose des deux côtés, la version la plus récente gagne : une leçon
  réécrite là-bas depuis remplace celle d'ici, une séance ou une carte reprise là-bas aussi. Un
  score suit la règle de l'app : le meilleur est gardé. Sans date pour trancher, celle d'ici reste ;
- un cours présent des deux côtés (la staging a pu partir d'une copie de la prod) est complété et
  mis à jour. S'il a été régénéré ou réorganisé d'un côté, les deux versions sont gardées, chacune
  avec sa progression, et le titre de la plus ancienne le dit ;
- tout se fait en une transaction, et relancer l'import n'ajoute rien en double.
"""

import argparse
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import (
    JSON,
    Connection,
    Engine,
    Table,
    create_engine,
    delete,
    func,
    insert,
    make_url,
    null,
    select,
    update,
)

import app.models  # noqa: F401  (enregistre les tables)
from app.config import get_settings
from app.db import Base

Row = dict[str, Any]
TABLES = Base.metadata.tables


class TransferError(Exception):
    """Import impossible ; rien n'a été modifié."""


@dataclass(frozen=True)
class Rule:
    """Comment importer une table. `key` : colonnes qui désignent la même ligne des deux côtés
    (une fois les identifiants traduits)."""

    key: tuple[str, ...]
    # Colonne vers un parent importé : seules les lignes de ces parents sont lues.
    parent: str | None = None
    # Lignes prises seulement si ce parent vient d'être ajouté (ou rempli) par l'import.
    only_new: bool = False
    # Lignes sans compte gardées (cartes communes d'un cours).
    shared_rows: bool = False
    # Colonnes facultatives sans lesquelles la ligne changerait de sens : non importée.
    required: tuple[str, ...] = ()
    # Identifiants sans clé étrangère : table visée, ou None (toujours vidé).
    loose: dict[str, str | None] = field(default_factory=dict)
    # Dates qui disent quand la ligne a changé : présente des deux côtés, la plus récente gagne.
    recent: tuple[str, ...] = ()


# Cours et leur plan, comptes et tables communes : traités à part (voir Transfer.run).
SPECIAL = {
    "users",
    "courses",
    "course_levels",
    "modules",
    "lessons",
    "papers",
    "trivia_questions",
}

# Jamais importées, avec la raison.
SKIPPED = {
    "auth_sessions": "se reconnecter ici",
    "claude_grants": "reconnecter ses apps d'IA ici",
    "login_providers": "services de connexion d'ici gardés",
    "login_identities": "relier de nouveau Google, GitHub ou Discord ici",
    "password_resets": "liens de nouveau mot de passe, propres à l'instance",
    "instance_settings": "réglages du site d'ici gardés",
    "price_catalog": "tarifs relevés automatiquement ici aussi",
    "admin_actions": "journal de l'administrateur de là-bas",
    "course_reports": "signalements d'autres comptes",
    "user_settings": "réglages d'IA d'ici gardés",
    "ai_connections": "clés d'IA d'ici gardées (chiffrées avec une autre SECRET_KEY)",
    "ai_roles": "réglages d'IA d'ici gardés",
    "ai_fallbacks": "réglages d'IA d'ici gardés",
    "ai_shares": "partages avec d'autres comptes",
    "ai_grants": "partages avec d'autres comptes",
    "ai_turns": "partages avec d'autres comptes",
    "cloud_jobs": "instances OVH jetables de là-bas, propres à l'instance",
    "trivia_question_subjects": "rangement de la banque commune, propre à l'instance",
    "trivia_twins": "doubles de la banque commune, propres à l'instance",
    "trivia_subjects": "rangement de la banque commune, propre à l'instance",
    "trivia_subject_moves": "rangement de la banque commune, propre à l'instance",
    "trivia_daily": "le défi du jour est commun à l'instance",
    "course_readers": "partages avec d'autres comptes",
    "course_offers": "partages avec d'autres comptes",
    "course_authors": "partages avec d'autres comptes",
    "exercise_shares": "partages avec d'autres comptes",
    "friendships": "liens avec d'autres comptes",
    "quiz_rooms": "salons en direct, sans intérêt une fois finis (les parties jouées suivent)",
    "quiz_room_players": "salons en direct",
    "quiz_room_invites": "salons en direct",
}

RULES = {
    "learner_settings": Rule(("user_id",)),
    "documents": Rule(("user_id", "created_at", "filename")),
    "chunks": Rule(("document_id", "position"), parent="document_id", only_new=True),
    "course_documents": Rule(("course_id", "document_id"), parent="course_id"),
    # Les leçons citent les papiers par leur numéro : celle d'un cours existant reste.
    "course_papers": Rule(("course_id", "paper_id"), parent="course_id", only_new=True),
    "lesson_papers": Rule(("lesson_id", "paper_id"), parent="lesson_id", only_new=True),
    "lesson_progress": Rule(("user_id", "lesson_id")),
    "lesson_views": Rule(("user_id", "lesson_id")),
    "course_unlocks": Rule(("user_id", "course_id")),
    "lesson_adaptations": Rule(("user_id", "lesson_id"), recent=("generated_at", "created_at")),
    "suggestions": Rule(("user_id", "created_at"), recent=("reviewed_at",)),
    "memory_notes": Rule(("user_id", "created_at", "text")),
    "assistant_messages": Rule(("user_id", "created_at", "role"), required=("course_id",)),
    "ai_usage": Rule(
        ("user_id", "created_at", "purpose", "model"),
        # `paid_by_id` vidé : `cost_source` « share » dit encore que c'était offert.
        loose={
            "course_id": "courses",
            "level_id": "course_levels",
            "connection_id": None,
            "paid_by_id": None,
            "context_id": None,
            "contributor_id": None,
        },
    ),
    "ai_prices": Rule(("user_id", "model")),
    "xp_events": Rule(("user_id", "created_at", "reason", "amount")),
    "user_badges": Rule(("user_id", "code")),
    "mistakes": Rule(("user_id", "lesson_id", "block_key"), recent=("reviewed_at", "created_at")),
    "flashcards": Rule(("course_id", "created_at", "front"), parent="course_id", shared_rows=True),
    "flashcard_states": Rule(("user_id", "card_id"), recent=("reviewed_at",)),
    "trivia_quizzes": Rule(("user_id", "created_at"), recent=("finished_at",)),
    "trivia_answers": Rule(("quiz_id", "question_id")),
    "trivia_progress": Rule(("user_id", "theme")),
    "trivia_reviews": Rule(("user_id", "question_id")),
    "trivia_ratings": Rule(("user_id", "question_id"), recent=("updated_at",)),
    "trivia_reports": Rule(("user_id", "question_id")),
    "workshops": Rule(("lesson_id", "block_index"), parent="lesson_id", only_new=True),
    "saved_ideas": Rule(("user_id", "topic_key")),
    "coach_sessions": Rule(
        ("user_id", "created_at"), required=("level_id", "module_id"), recent=("updated_at",)
    ),
    # Tours d'une séance ajoutée ou reprise de là-bas ; une séance gardée d'ici n'en reçoit pas.
    "coach_turns": Rule(("session_id", "created_at", "role"), parent="session_id", only_new=True),
    "exercises": Rule(("user_id", "course_id", "created_at")),
    "exercise_files": Rule(("user_id", "exercise_id", "created_at", "filename")),
    "exercise_work": Rule(("user_id", "exercise_id"), recent=("updated_at",)),
    "exercise_messages": Rule(("user_id", "exercise_id", "created_at", "role")),
}

# Liens vers le cours d'un autre compte, dont cette copie était partie : perdus à l'import.
NO_ORIGIN = "copied_from_id"

# Colonnes reprises quand la ligne est encore vide ici, ou plus récente là-bas.
LESSON_CONTENT = (
    "summary",
    "blocks",
    "generated_at",
    "updated_at",
    "generation_error",
    "generated_by",
    "review",
    "reviewed_by",
    "review_rewrites",
    "review_error",
    "notions",
    "sources",
)
LEVEL_PLAN = ("status", "error", "description", "notions")
COURSE_PLAN = ("status", "error", "title", "description")
COURSE_INFO = ("title", "description", "brief", "domain", "discipline")
OLDER = " (version d'avant)"


def _newer(theirs: Any, mine: Any) -> bool:
    return theirs is not None and (mine is None or theirs > mine)


def _latest(*dates: Any) -> Any:
    return max((d for d in dates if d is not None), default=None)


class Maps:
    """Identifiant là-bas → identifiant ici, par table."""

    def __init__(self) -> None:
        self.ids: dict[str, dict[int, int]] = {}

    def of(self, table: str) -> dict[int, int]:
        return self.ids.setdefault(table, {})

    def get(self, table: str, old: Any) -> int | None:
        return self.of(table).get(old) if isinstance(old, int) else None

    def many(self, table: str, old: Iterable[Any]) -> list[int]:
        return [new for o in old if (new := self.get(table, o)) is not None]


# --- Identifiants rangés dans des colonnes JSON ----------------------------------------------


def _ranking(maps: Maps, value: Any) -> Any:
    """Classement des sources : clés « paper:12 » et « document:3 »."""
    items = []
    for item in value.get("items", []):
        kind, _, old = str(item.get("key")).partition(":")
        table = {"paper": "papers", "document": "documents"}.get(kind)
        new = maps.get(table, int(old)) if table and old.isdigit() else None
        if new is not None:
            items.append({**item, "key": f"{kind}:{new}"})
    return {**value, "items": items}


def _kept(maps: Maps, value: Any) -> Any:
    ids = maps.of("modules")
    return {str(ids[int(k)]): v for k, v in value.items() if int(k) in ids}


def _regeneration(maps: Maps, value: Any) -> Any:
    """Parties déjà faites par compte : seulement celles du compte importé."""
    users = maps.of("users")
    done = {str(users[int(k)]): v for k, v in value.get("done", {}).items() if int(k) in users}
    return {**value, "done": done}


def _ai_options(_maps: Maps, value: Any) -> Any:
    """Les IA choisies sont des connexions de l'autre instance : retour à celles du compte."""
    return {k: None if k in ("main", "light", "review") else v for k, v in value.items()}


def _sources(maps: Maps, value: Any) -> Any:
    return [{**s, "document_id": maps.get("documents", s.get("document_id"))} for s in value]


def _plan(maps: Maps, value: Any) -> Any:
    return [
        {**p, "lesson_id": new}
        for p in value
        if (new := maps.get("lessons", p.get("lesson_id"))) is not None
    ]


def _lessons(maps: Maps, value: Any) -> Any:
    return maps.many("lessons", value)


def _questions(maps: Maps, value: Any) -> Any:
    return maps.many("trivia_questions", value)


JSON_IDS: dict[str, dict[str, Callable[[Maps, Any], Any]]] = {
    "courses": {
        "sources_ranking": _ranking,
        "kept_modules": _kept,
        "regeneration": _regeneration,
        "ai_options": _ai_options,
        "received_docs": lambda _maps, _value: None,  # va avec copied_from_id
    },
    "lessons": {"sources": _sources},
    # Comparée à la banque de là-bas, pas à celle d'ici.
    "trivia_questions": {"compared": lambda _maps, _value: False},
    "coach_sessions": {"plan": _plan, "covered": _lessons},
    "coach_turns": {"lesson_ids": _lessons},
    "trivia_quizzes": {"question_ids": _questions},
}


# --- Plan d'un cours --------------------------------------------------------------------------


@dataclass
class Tree:
    """Plan d'un cours, chaque élément désigné par son titre et sa place dans son parent."""

    levels: dict[Any, Row] = field(default_factory=dict)
    modules: dict[Any, Row] = field(default_factory=dict)
    lessons: dict[Any, Row] = field(default_factory=dict)

    def keys(self) -> set[Any]:
        return {*self.levels, *self.modules, *self.lessons}

    def parts(self) -> Iterator[tuple[str, dict[Any, Row]]]:
        yield "course_levels", self.levels
        yield "modules", self.modules
        yield "lessons", self.lessons


def _rows(conn: Connection, table: Table, *where: Any) -> list[Row]:
    order = [c for c in table.primary_key.columns]
    return [dict(r) for r in conn.execute(select(table).where(*where).order_by(*order)).mappings()]


def _numbered(rows: Iterable[Row], key: Callable[[Row], Any]) -> dict[Any, Row]:
    """Lignes par clé ; deux éléments de même titre sont distingués par leur ordre."""
    seen: Counter[Any] = Counter()
    result = {}
    for row in sorted(rows, key=lambda r: (r["position"], r["id"])):
        base = key(row)
        result[(base, seen[base])] = row
        seen[base] += 1
    return result


def _tree(conn: Connection, course_id: int) -> Tree:
    levels, modules, lessons = (TABLES[t] for t in ("course_levels", "modules", "lessons"))
    tree = Tree()
    tree.levels = _numbered(
        _rows(conn, levels, levels.c.course_id == course_id),
        lambda r: ("level", r["level"], r["part"], tuple(r["path"] or []), r["title"]),
    )
    level_keys = {r["id"]: k for k, r in tree.levels.items()}
    tree.modules = _numbered(
        _rows(conn, modules, modules.c.course_id == course_id),
        lambda r: ("module", level_keys.get(r["level_id"]), r["kind"], r["title"]),
    )
    module_keys = {r["id"]: k for k, r in tree.modules.items()}
    tree.lessons = _numbered(
        _rows(
            conn,
            lessons,
            lessons.c.module_id.in_(select(modules.c.id).where(modules.c.course_id == course_id)),
        ),
        lambda r: ("lesson", module_keys[r["module_id"]], r["kind"], r["title"]),
    )
    return tree


# --- Import -----------------------------------------------------------------------------------


@dataclass
class Report:
    added: Counter[str] = field(default_factory=Counter)
    filled: Counter[str] = field(default_factory=Counter)
    # Lignes présentes des deux côtés, reprises de là-bas (plus récentes, ou meilleur score).
    updated: Counter[str] = field(default_factory=Counter)
    # Lignes présentes des deux côtés mais différentes : version d'ici gardée.
    kept: Counter[str] = field(default_factory=Counter)
    # Lignes du compte qui dépendent d'un contenu non importé (cours d'un autre compte).
    dropped: Counter[str] = field(default_factory=Counter)
    new_courses: list[str] = field(default_factory=list)
    completed_courses: list[str] = field(default_factory=list)
    # Les deux versions gardées : (titre de celle de là-bas, titre de celle d'ici).
    separate_courses: list[tuple[str, str]] = field(default_factory=list)

    def changes(self) -> int:
        return self.added.total() + self.filled.total() + self.updated.total()


class Transfer:
    def __init__(self, source: Connection, target: Connection) -> None:
        self.source = source
        self.target = target
        self.maps = Maps()
        self.report = Report()
        # Identifiants (là-bas) des lignes ajoutées ou remplies ici, par table.
        self.fresh: dict[str, set[int]] = {}
        # JSON à traduire à la fin, quand tous les identifiants sont connus.
        self._json: list[tuple[Table, int, dict[str, Any]]] = []

    def run(self, email: str, target_email: str | None = None) -> Report:
        old = self._account(self.source, email, "sur l'autre instance")
        new = self._account(self.target, target_email or email, "ici")
        self.maps.of("users")[old] = new
        self._papers(old)
        self._questions(old)
        self._courses(old, new)
        for table in Base.metadata.sorted_tables:
            if table.name in RULES:
                self._table(table, RULES[table.name], old)
        self._exercise_links(old)
        for table, new_id, values in self._json:
            fixed = {
                col: null() if (v := JSON_IDS[table.name][col](self.maps, value)) is None else v
                for col, value in values.items()
            }
            self.target.execute(update(table).where(table.c.id == new_id).values(fixed))
        return self.report

    @staticmethod
    def _account(conn: Connection, email: str, where: str) -> int:
        users = TABLES["users"]
        found = conn.scalar(select(users.c.id).where(users.c.email == email.strip().lower()))
        if found is None:
            raise TransferError(f"Compte {email} introuvable {where}.")
        return int(found)

    # Écriture -------------------------------------------------------------------------------

    def _translate(self, table: Table, row: Row) -> Row | None:
        """La ligne avec les identifiants d'ici ; None si elle dépend d'un contenu absent."""
        rule = RULES.get(table.name)
        result = {k: v for k, v in row.items() if k != "id"}
        for column in table.columns:
            old = row[column.name]
            if old is None:
                continue
            if column.name == NO_ORIGIN:
                result[column.name] = None
                continue
            for fk in column.foreign_keys:
                new = self.maps.get(fk.column.table.name, old)
                if new is None and (not column.nullable or (rule and column.name in rule.required)):
                    return None
                result[column.name] = new
        for name, target in (rule.loose if rule else {}).items():
            result[name] = self.maps.get(target, row[name]) if target else None
        return result

    def _write(self, table: Table, old: Row, values: Row) -> None:
        # None dans une colonne JSON : NULL en base, et non la valeur JSON « null ».
        clean = {
            k: null() if v is None and isinstance(table.c[k].type, JSON) else v
            for k, v in values.items()
        }
        done = self.target.execute(insert(table).values(clean))
        self.report.added[table.name] += 1
        if "id" in table.c:
            assert done.inserted_primary_key is not None
            new_id = int(done.inserted_primary_key[0])
            self.maps.of(table.name)[old["id"]] = new_id
            self.fresh.setdefault(table.name, set()).add(old["id"])
            self._later(table, new_id, old)

    def _later(self, table: Table, new_id: int, old: Row, only: Iterable[str] = ()) -> None:
        wanted = [c for c in JSON_IDS.get(table.name, {}) if not only or c in only]
        values = {c: old[c] for c in wanted if old[c] is not None}
        if values:
            self._json.append((table, new_id, values))

    def _fill(
        self, table: Table, old: Row, new_id: int, columns: tuple[str, ...], count: Counter[str]
    ) -> None:
        values = {
            c: null() if old[c] is None and isinstance(table.c[c].type, JSON) else old[c]
            for c in columns
        }
        self.target.execute(update(table).where(table.c.id == new_id).values(values))
        count[table.name] += 1
        self.fresh.setdefault(table.name, set()).add(old["id"])
        self._later(table, new_id, old, only=columns)

    def _differs(self, table: Table, mine: Row, theirs: Row) -> bool:
        # `first` et `ai_model` sont recalculés à l'import (voir _refused).
        skip = {"id", NO_ORIGIN, "first", "ai_model", *JSON_IDS.get(table.name, {})}
        skip |= {c.name for c in table.columns if c.foreign_keys}
        skip |= set(RULES[table.name].loose)
        return any(mine[k] != v for k, v in theirs.items() if k not in skip)

    # Tables communes à tous les comptes -----------------------------------------------------

    def _common(self, name: str, ids: set[int], key: tuple[str, ...]) -> None:
        """Lignes d'une table commune dont l'import a besoin : retrouvées ici, sinon ajoutées."""
        table = TABLES[name]
        if not ids:
            return
        for row in _rows(self.source, table, table.c.id.in_(ids)):
            found = self.target.scalar(
                select(table.c.id).where(*(table.c[k] == row[k] for k in key))
            )
            if found is not None:
                self.maps.of(name)[row["id"]] = int(found)
            elif (values := self._translate(table, row)) is not None:
                self._write(table, row, values)

    def _papers(self, user: int) -> None:
        courses, modules, lessons = (TABLES[t] for t in ("courses", "modules", "lessons"))
        of_course, of_lesson = TABLES["course_papers"], TABLES["lesson_papers"]
        mine = select(courses.c.id).where(courses.c.user_id == user)
        ids = set(
            self.source.scalars(select(of_course.c.paper_id).where(of_course.c.course_id.in_(mine)))
        ) | set(
            self.source.scalars(
                select(of_lesson.c.paper_id)
                .join(lessons, lessons.c.id == of_lesson.c.lesson_id)
                .join(modules, modules.c.id == lessons.c.module_id)
                .where(modules.c.course_id.in_(mine))
            )
        )
        self._common("papers", ids, ("source", "external_id"))

    def _questions(self, user: int) -> None:
        ids: set[int] = set()
        quizzes = TABLES["trivia_quizzes"]
        for listed in self.source.scalars(
            select(quizzes.c.question_ids).where(quizzes.c.user_id == user)
        ):
            ids.update(listed)
        for name in ("trivia_answers", "trivia_reviews", "trivia_ratings", "trivia_reports"):
            table = TABLES[name]
            ids.update(
                self.source.scalars(select(table.c.question_id).where(table.c.user_id == user))
            )
        self._common("trivia_questions", ids, ("fingerprint",))

    # Cours ----------------------------------------------------------------------------------

    def _courses(self, old_user: int, new_user: int) -> None:
        courses = TABLES["courses"]
        for row in _rows(self.source, courses, courses.c.user_id == old_user):
            theirs = _tree(self.source, row["id"])
            twins = _rows(
                self.target,
                courses,
                courses.c.user_id == new_user,
                courses.c.created_at == row["created_at"],
            )
            match: tuple[Row, Tree] | None = None
            for twin in twins:
                mine = _tree(self.target, twin["id"])
                if mine.keys() <= theirs.keys() or theirs.keys() <= mine.keys():
                    match = (twin, mine)
                    break
            if match is not None:
                self._complete(row, theirs, *match)
                continue
            values = self._translate(courses, row)
            assert values is not None
            # Le lien de partage et la publication restent ceux de l'autre instance.
            values |= {"share_token": None, "visibility": "private", "published_at": None}
            if twins:
                values["title"] = self._name_versions(row, theirs, twins[-1])
            else:
                self.report.new_courses.append(row["title"])
            self._write(courses, row, values)
            self._add_missing(theirs, Tree())

    def _name_versions(self, row: Row, theirs: Tree, twin: Row) -> str:
        """Cours régénéré ou réorganisé d'un côté : les deux restent, le titre du plus ancien le
        dit. Renvoie le titre de celui qui arrive."""
        title, here = row["title"], twin["title"]
        mine = _tree(self.target, twin["id"])
        if _newer(self._tree_time(self.target, mine), self._tree_time(self.source, theirs)):
            title = title[: 300 - len(OLDER)] + OLDER
        elif not here.endswith(OLDER):
            here = here[: 300 - len(OLDER)] + OLDER
            table = TABLES["courses"]
            self.target.execute(update(table).where(table.c.id == twin["id"]).values(title=here))
        self.report.separate_courses.append((title, here))
        return str(title)

    @staticmethod
    def _content_time(conn: Connection, lesson: Row) -> Any:
        """Dernier changement du contenu d'une leçon : écriture, suggestion appliquée, atelier
        (ces deux-là ne changent pas la date de la leçon)."""
        suggestions, workshops = TABLES["suggestions"], TABLES["workshops"]
        applied = conn.scalar(
            select(func.max(suggestions.c.reviewed_at)).where(
                suggestions.c.lesson_id == lesson["id"], suggestions.c.apply_status == "applied"
            )
        )
        prepared = conn.scalar(
            select(func.max(workshops.c.finished_at)).where(
                workshops.c.lesson_id == lesson["id"], workshops.c.status == "done"
            )
        )
        return _latest(lesson["generated_at"], lesson["updated_at"], applied, prepared)

    def _tree_time(self, conn: Connection, tree: Tree) -> Any:
        written = [le for le in tree.lessons.values() if le["blocks"] is not None]
        return _latest(*(self._content_time(conn, le) for le in written))

    def _complete(self, row: Row, theirs: Tree, twin: Row, mine: Tree) -> None:
        """Même cours des deux côtés : ajoute ce qui manque ici, reprend ce qui est plus récent."""
        courses = TABLES["courses"]
        self.maps.of("courses")[row["id"]] = twin["id"]
        before = self.report.changes()
        if twin["status"] != "ready" and row["status"] == "ready":
            self._fill(courses, row, twin["id"], COURSE_PLAN, self.report.filled)
        elif _newer(self._tree_time(self.source, theirs), self._tree_time(self.target, mine)):
            if any(row[c] != twin[c] for c in COURSE_INFO):
                self._fill(courses, row, twin["id"], COURSE_INFO, self.report.updated)
        # Ses papiers restent ceux d'ici (voir RULES) : ce n'est pas un nouveau cours.
        self.fresh.get("courses", set()).discard(row["id"])
        self._add_missing(theirs, mine)
        if before != self.report.changes():
            self.report.completed_courses.append(twin["title"])

    def _add_missing(self, theirs: Tree, mine: Tree) -> None:
        for (name, rows), (_, existing) in zip(theirs.parts(), mine.parts(), strict=True):
            table = TABLES[name]
            for key, row in rows.items():
                here = existing.get(key)
                if here is None:
                    values = self._translate(table, row)
                    assert values is not None  # le parent vient d'être traité
                    self._write(table, row, values)
                    continue
                self.maps.of(name)[row["id"]] = here["id"]
                if name == "lessons":
                    self._lesson(table, row, here)
                elif name == "course_levels" and row["status"] == "ready":
                    if here["status"] != "ready":
                        self._fill(table, row, here["id"], LEVEL_PLAN, self.report.filled)

    def _lesson(self, table: Table, row: Row, here: Row) -> None:
        """Leçon présente des deux côtés : le contenu le plus récent."""
        if row["blocks"] is None or row["blocks"] == here["blocks"]:
            return
        if here["blocks"] is None:
            self._fill(table, row, here["id"], LESSON_CONTENT, self.report.filled)
            return
        if not _newer(self._content_time(self.source, row), self._content_time(self.target, here)):
            self.report.kept[table.name] += 1
            return
        # Papiers cités et ateliers vont avec le contenu : ceux de la nouvelle version suivent.
        for name in ("lesson_papers", "workshops"):
            linked = TABLES[name]
            self.target.execute(delete(linked).where(linked.c.lesson_id == here["id"]))
        self._fill(table, row, here["id"], LESSON_CONTENT, self.report.updated)

    # Autres tables --------------------------------------------------------------------------

    def _table(self, table: Table, rule: Rule, user: int) -> None:
        where = []
        if "user_id" in table.c:
            mine = table.c.user_id == user
            where.append(mine | table.c.user_id.is_(None) if rule.shared_rows else mine)
        if rule.parent:
            parent = next(iter(table.c[rule.parent].foreign_keys)).column.table.name
            ids = self.fresh.get(parent, set()) if rule.only_new else set(self.maps.of(parent))
            if not ids:
                return
            where.append(table.c[rule.parent].in_(ids))
        for row in _rows(self.source, table, *where):
            values = self._translate(table, row)
            if values is None:
                self.report.dropped[table.name] += 1
                continue
            here = self._existing(table, rule, values)
            if here is not None:
                if "id" in table.c:
                    self.maps.of(table.name)[row["id"]] = here["id"]
                if self._differs(table, here, values):
                    self._merge(table, rule, row, here, values)
                continue
            if self._refused(table, values):
                self.report.dropped[table.name] += 1
                continue
            self._write(table, row, values)

    def _merge(self, table: Table, rule: Rule, row: Row, here: Row, values: Row) -> None:
        """Ligne du compte différente des deux côtés : meilleur score, ou version plus récente."""
        if table.name == "lesson_progress":
            new = self._best_progress(here, values)
        elif _newer(
            _latest(*(row[c] for c in rule.recent)), _latest(*(here[c] for c in rule.recent))
        ):
            self._refused(table, values)
            new = {k: v for k, v in values.items() if k not in rule.key}
        else:
            new = {}
        if all(here[k] == v for k, v in new.items()):
            self.report.kept[table.name] += 1
            return
        clean = {
            k: null() if v is None and isinstance(table.c[k].type, JSON) else v
            for k, v in new.items()
        }
        same = [table.c[k.name] == here[k.name] for k in table.primary_key.columns]
        self.target.execute(update(table).where(*same).values(clean))
        self.report.updated[table.name] += 1
        if "id" in table.c:
            self.fresh.setdefault(table.name, set()).add(row["id"])
            self._later(table, here["id"], row)

    def _best_progress(self, here: Row, theirs: Row) -> Row:
        """Même règle que `courses.service.record_progress` : le meilleur score reste, sauf si la
        leçon a été bien modifiée depuis ; la date est la dernière."""
        lessons = TABLES["lessons"]
        changed = self.target.scalar(
            select(lessons.c.updated_at).where(lessons.c.id == here["lesson_id"])
        )
        stale_here = _newer(changed, here["completed_at"])
        stale_theirs = _newer(changed, theirs["completed_at"])
        if stale_here != stale_theirs:
            best = theirs if stale_here else here
        else:
            ahead = theirs["score_correct"] * here["score_total"]
            behind = here["score_correct"] * theirs["score_total"]
            best = theirs if ahead > behind or not here["score_total"] else here
        return {
            "score_correct": best["score_correct"],
            "score_total": best["score_total"],
            "completed_at": _latest(here["completed_at"], theirs["completed_at"]),
            "validates_level": here["validates_level"] or theirs["validates_level"],
        }

    def _existing(self, table: Table, rule: Rule, values: Row) -> Row | None:
        found = self.target.execute(
            select(table).where(*(table.c[k] == values[k] for k in rule.key)).limit(1)
        )
        row = found.mappings().first()
        return dict(row) if row is not None else None

    def _refused(self, table: Table, values: Row) -> bool:
        """Règles propres à une table, au moment d'ajouter une ligne."""
        if table.name == "trivia_quizzes" and values["kind"] == "daily":
            # Un seul défi par jour et par compte : celui d'ici reste.
            return self._any(table, user_id=values["user_id"], kind="daily", day=values["day"])
        if table.name == "trivia_answers" and values["first"]:
            # « Première réponse » : une seule par compte et par question.
            values["first"] = not self._any(
                table, user_id=values["user_id"], question_id=values["question_id"], first=True
            )
        if table.name == "coach_sessions":
            values["ai_model"] = None  # va avec ai_connection_id, non importé
        return False

    def _any(self, table: Table, **values: Any) -> bool:
        where = [table.c[k] == v for k, v in values.items()]
        return bool(self.target.scalar(select(func.count()).select_from(table).where(*where)))

    def _exercise_links(self, user: int) -> None:
        """Exercice dont un autre est la suite : relié une fois les deux importés."""
        table = TABLES["exercises"]
        fresh = self.fresh.get("exercises", set())
        for row in _rows(self.source, table, table.c.user_id == user):
            follows = self.maps.get("exercises", row["follows_id"])
            if row["id"] in fresh and follows is not None:
                new_id = self.maps.of("exercises")[row["id"]]
                self.target.execute(
                    update(table).where(table.c.id == new_id).values(follows_id=follows)
                )


def transfer(
    source: Engine, target: Engine, email: str, target_email: str | None = None, dry: bool = False
) -> Report:
    """Importe le compte. `dry` : tout est fait puis annulé, pour montrer le bilan."""
    with source.connect() as src, target.connect() as dst, dst.begin() as transaction:
        report = Transfer(src, dst).run(email, target_email)
        if dry:
            transaction.rollback()
        return report


# --- Ligne de commande ------------------------------------------------------------------------

LABELS = {
    "documents": "documents",
    "course_levels": "niveaux ou chapitres",
    "modules": "modules",
    "lessons": "leçons et tests",
    "lesson_progress": "progressions de leçon",
    "xp_events": "gains d'XP",
    "user_badges": "badges",
    "mistakes": "erreurs à revoir",
    "flashcards": "cartes de mémorisation",
    "flashcard_states": "états de cartes",
    "coach_sessions": "séances de révision",
    "exercises": "exercices",
    "exercise_files": "fichiers d'exercice",
    "assistant_messages": "messages avec l'assistant",
    "trivia_quizzes": "parties de Culture G",
    "ai_usage": "appels d'IA (page Coûts)",
    "saved_ideas": "idées gardées",
    "learner_settings": "objectif du jour et fuseau",
    "courses": "cours",
}


def _lines(title: str, counts: Counter[str]) -> list[str]:
    if not counts:
        return []
    return [title, *(f"  - {LABELS.get(t, t)} : {n}" for t, n in sorted(counts.items()))]


def describe(report: Report) -> str:
    lines: list[str] = []
    for title, courses in (
        ("Cours ajoutés :", report.new_courses),
        ("Cours déjà ici, complétés ou mis à jour :", report.completed_courses),
    ):
        if courses:
            lines += [title, *(f"  - {c}" for c in courses)]
    if report.separate_courses:
        lines.append("Cours régénérés ou réorganisés, les deux versions sont gardées :")
        lines += [f"  - « {a} » arrive, « {b} » reste" for a, b in report.separate_courses]
    lines += _lines("Ajouté :", report.added)
    lines += _lines("Encore vide ici, rempli :", report.filled)
    lines += _lines("Plus récent là-bas (ou meilleur score), repris :", report.updated)
    lines += _lines("Différent, mais plus récent ou meilleur ici, gardé :", report.kept)
    lines += _lines(
        "Non importé (cours d'un autre compte, ou défi du jour déjà fait ici) :", report.dropped
    )
    if not report.changes():
        lines.insert(0, "Rien à ajouter : tout est déjà ici.")
    return "\n".join(lines)


def accounts(engine: Engine) -> list[tuple[str, bool, int]]:
    """Comptes d'une base : adresse, administrateur, nombre de cours."""
    users, courses = TABLES["users"], TABLES["courses"]
    stmt = (
        select(users.c.email, users.c.is_admin, func.count(courses.c.id))
        .outerjoin(courses, courses.c.user_id == users.c.id)
        .group_by(users.c.id)
        .order_by(users.c.is_admin.desc(), users.c.id)
    )
    with engine.connect() as conn:
        return [(r[0], r[1], r[2]) for r in conn.execute(stmt)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Importe un compte depuis une autre base.")
    parser.add_argument("--base", required=True, help="base à lire, sur le même serveur")
    parser.add_argument("--comptes", action="store_true", help="liste les comptes de cette base")
    parser.add_argument("--compte", help="compte à importer")
    parser.add_argument("--vers", help="compte d'ici qui reçoit (par défaut : la même adresse)")
    parser.add_argument("--essai", action="store_true", help="montre le bilan sans rien écrire")
    args = parser.parse_args(argv)
    url = make_url(get_settings().database_url)
    if args.base == url.database:
        print("La base à lire est celle de cette instance.", file=sys.stderr)
        return 1
    source, target = create_engine(url.set(database=args.base)), create_engine(url)
    if args.comptes:
        for email, is_admin, count in accounts(source):
            print(f"{email}\t{'administrateur' if is_admin else 'compte'}\t{count} cours")
        return 0
    if not args.compte:
        parser.error("--compte est obligatoire")
    try:
        report = transfer(source, target, args.compte, args.vers, dry=args.essai)
    except TransferError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(describe(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
