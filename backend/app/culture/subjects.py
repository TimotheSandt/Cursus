"""Sujets précis de la banque : noms, rangement et recherche (CUL-18).

Un sujet tapé est corrigé par l'IA, puis reconnu s'il existe déjà sous un autre nom (une ligne
« autre nom » évite de reposer la question à l'IA). Chaque sujet est rangé sous un thème général
ou sous un sujet plus large, sur plusieurs niveaux : « Cinéma et séries », « Star Wars », puis un
film. Les joueurs n'en voient rien : pour eux, les sujets sont une simple liste. En rangeant un
nouveau sujet, l'IA peut en déplacer quelques autres ; l'administrateur voit ces déplacements,
les annule, et ce qu'il a rangé lui-même n'est plus touché.

Rien ici ne modifie ni ne supprime une question : elles gardent le nom sous lequel elles ont
été écrites, et tout se rassemble à la lecture. Un sujet d'avant ce rangement n'a pas encore de
ligne : il est rangé la prochaine fois que l'IA range quelque chose.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.base import Provider
from app.culture import rules, similar
from app.models import (
    TriviaQuestion,
    TriviaQuestionSubject,
    TriviaSubject,
    TriviaSubjectMove,
)

# Sujets déjà rangés que l'IA peut déplacer en rangeant un nouveau sujet.
MAX_MOVES = 5
# Niveaux de sujets sous un thème général, au plus.
MAX_DEPTH = 5


def key_of(subject: str) -> str:
    return rules.normalize(subject)[:120]


def clean_name(subject: str) -> str:
    return " ".join(subject.split())[:120].strip()


class Tree:
    """Tous les sujets rangés, lus une fois."""

    def __init__(self, session: Session) -> None:
        self.rows = {row.key: row for row in session.scalars(select(TriviaSubject))}

    def canonical(self, key: str) -> str:
        """Clé du sujet dont `key` est un autre nom (elle-même sinon)."""
        row = self.rows.get(key)
        return row.alias_of if row is not None and row.alias_of else key

    def get(self, key: str) -> TriviaSubject | None:
        """Ligne du sujet (jamais celle d'un autre nom), s'il est rangé."""
        return self.rows.get(self.canonical(key))

    def subjects(self) -> list[TriviaSubject]:
        return [row for row in self.rows.values() if row.alias_of is None]

    def aliases(self, key: str) -> list[TriviaSubject]:
        return [row for row in self.rows.values() if row.alias_of == key]

    def children(self, key: str) -> list[TriviaSubject]:
        return [row for row in self.subjects() if row.parent_key == key]

    def names_of(self, key: str) -> set[str]:
        """Toutes les clés dont les questions portent ce sujet : la sienne et ses autres noms."""
        return {key, *(row.key for row in self.aliases(key))}

    def below(self, key: str) -> list[list[TriviaSubject]]:
        """Ce que contient le sujet, niveau par niveau."""
        return self._levels(self.children(key))

    def under_theme(self, theme: str | None) -> list[list[TriviaSubject]]:
        """Sujets d'un thème général (None : tous), niveau par niveau, sans les personnels."""
        return self._levels(
            [
                row
                for row in self.subjects()
                if not row.parent_key and not row.personal and theme in (None, row.theme)
            ]
        )

    def _levels(self, level: list[TriviaSubject]) -> list[list[TriviaSubject]]:
        levels: list[list[TriviaSubject]] = []
        while level and len(levels) < MAX_DEPTH:
            levels.append(level)
            level = [child for row in level for child in self.children(row.key)]
        return levels

    def ancestors(self, row: TriviaSubject) -> list[TriviaSubject]:
        found: list[TriviaSubject] = []
        while row.parent_key and (parent := self.get(row.parent_key)) and parent not in found:
            found.append(parent)
            row = parent
        return found


@dataclass(frozen=True)
class BankQuestion:
    id: int
    theme: str
    difficulty: int


class Bank:
    """Questions actives des sujets précis, rassemblées par sujet."""

    def __init__(self, session: Session) -> None:
        self.tree = Tree(session)
        # Par clé d'origine : nom, puis questions écrites pour ce nom ou reprises pour lui.
        self._own: dict[str, tuple[str, dict[int, BankQuestion]]] = {}
        q = TriviaQuestion
        for key, name, qid, theme, difficulty in session.execute(
            select(q.subject_key, q.subject, q.id, q.theme, q.difficulty).where(
                q.status == "active", q.subject_key != ""
            )
        ):
            self._own.setdefault(key, (name, {}))[1][qid] = BankQuestion(qid, theme, difficulty)
        link = TriviaQuestionSubject
        for key, name, qid, theme, difficulty in session.execute(
            select(link.subject_key, link.subject, q.id, q.theme, q.difficulty)
            .join(q, q.id == link.question_id)
            .where(q.status == "active")
        ):
            self._own.setdefault(key, (name, {}))[1][qid] = BankQuestion(qid, theme, difficulty)

    def keys(self) -> list[str]:
        """Sujets connus : rangés, ou présents seulement dans les questions."""
        return list(
            dict.fromkeys(
                [*(row.key for row in self.tree.subjects()), *map(self.tree.canonical, self._own)]
            )
        )

    def own(self, key: str) -> dict[int, BankQuestion]:
        """Questions du sujet lui-même."""
        found: dict[int, BankQuestion] = {}
        for k in self.tree.names_of(key):
            if k in self._own:
                found.update(self._own[k][1])
        return found

    def questions(self, key: str) -> dict[int, BankQuestion]:
        """Questions qui peuvent servir à une partie sur ce sujet : les siennes et celles des
        sujets qu'il contient."""
        found = self.own(key)
        for level in self.levels(key):
            for ids in level.values():
                for qid in ids:
                    found.setdefault(qid, BankQuestion(qid, "", 1))
        return found

    def levels(self, key: str) -> list[dict[str, dict[int, int]]]:
        return self._usable(self.tree.below(key))

    def theme_levels(self, theme: str | None) -> list[dict[str, dict[int, int]]]:
        return self._usable(self.tree.under_theme(theme))

    def _usable(self, levels: list[list[TriviaSubject]]) -> list[dict[str, dict[int, int]]]:
        """Pour chaque niveau en dessous : sujet → questions utilisables, avec leur difficulté
        pour qui n'a pas choisi ce sujet. Une question facile sur un film en particulier est
        moyenne parmi des questions de cinéma ; une difficile est trop pointue."""
        out = []
        for depth, rows in enumerate(levels, 1):
            hardest = max(1, rules.MAX_LEVEL - depth)
            out.append(
                {
                    row.key: {
                        q.id: min(rules.MAX_LEVEL, q.difficulty + depth)
                        for q in self.own(row.key).values()
                        if q.difficulty <= hardest
                    }
                    for row in rows
                }
            )
        return out

    def name(self, key: str) -> str | None:
        row = self.tree.get(key)
        if row is not None:
            return row.name
        return self._own[key][0] if key in self._own else None

    def theme(self, key: str) -> str:
        """Thème où il est rangé, sinon celui de la plupart de ses questions."""
        row = self.tree.get(key)
        if row is not None:
            return row.theme
        counts = Counter(q.theme for q in self.own(key).values())
        return counts.most_common(1)[0][0] if counts else ""


def on_subject(session: Session, subject_key: str) -> ColumnElement[bool]:
    """Questions de ce sujet : écrites pour lui (sous tous ses noms) ou reprises d'ailleurs
    (CUL-15) ; pas celles des sujets qu'il contient."""
    tree = Tree(session)
    keys = sorted(tree.names_of(tree.canonical(subject_key)))
    linked = select(TriviaQuestionSubject.question_id).where(
        TriviaQuestionSubject.subject_key.in_(keys)
    )
    return or_(TriviaQuestion.subject_key.in_(keys), TriviaQuestion.id.in_(linked))


def is_sorted(session: Session, subject: str) -> bool:
    """L'IA (ou l'administrateur) connaît déjà ce nom : pas besoin de la redemander."""
    return session.get(TriviaSubject, key_of(subject)) is not None


def known_name(session: Session, subject: str) -> str:
    """Nom du sujet en banque que désigne `subject`, sinon `subject` tel quel."""
    key = key_of(subject)
    row = session.get(TriviaSubject, key)
    if row is not None and row.alias_of:
        row = session.get(TriviaSubject, row.alias_of)
    if row is not None:
        return row.name
    return (
        session.scalar(
            select(TriviaQuestion.subject).where(TriviaQuestion.subject_key == key).limit(1)
        )
        or session.scalar(
            select(TriviaQuestionSubject.subject)
            .where(TriviaQuestionSubject.subject_key == key)
            .limit(1)
        )
        or clean_name(subject)
    )


def link_questions(
    session: Session, user_id: int, question_ids: Iterable[int], subject: str
) -> int:
    """Fait servir aussi ces questions pour `subject` ; renvoie le nombre rattaché."""
    name, key = clean_name(subject), key_of(subject)
    linked = 0
    for qid in question_ids:
        try:
            with session.begin_nested():
                session.add(
                    TriviaQuestionSubject(
                        question_id=qid, subject_key=key, subject=name, created_by=user_id
                    )
                )
        except IntegrityError:
            continue  # rattachée en même temps par un autre compte
        linked += 1
    session.commit()
    return linked


# --- Rangement ----------------------------------------------------------------------------


def place(tree: Tree, row: TriviaSubject, theme: str, parent_key: str | None) -> bool:
    """Range `row` et ce qu'il contient (sans commit). Refuse, sans rien changer, une place
    impossible : sous lui-même, trop profond, ou dans un groupe pour un sujet personnel."""
    parent = tree.get(parent_key) if parent_key else None
    if parent_key and parent is None:
        return False
    if parent is not None:
        above = [parent, *tree.ancestors(parent)]
        depth = len(above) + 1 + len(tree.below(row.key))
        if row in above or parent.personal or row.personal or depth > MAX_DEPTH:
            return False
    row.parent_key = parent.key if parent is not None else None
    row.theme = parent.theme if parent is not None else theme
    for level in tree.below(row.key):
        for child in level:
            child.theme = row.theme
    return True


def set_personal(tree: Tree, row: TriviaSubject, personal: bool) -> None:
    """Un sujet personnel n'est dans aucun groupe et n'en contient pas."""
    row.personal = personal
    if personal:
        for child in tree.children(row.key):
            child.parent_key = row.parent_key
        row.parent_key = None


def move(
    session: Session, tree: Tree, row: TriviaSubject, theme: str, parent_key: str | None
) -> bool:
    """Déplace un sujet déjà rangé en gardant de quoi l'annuler ; renvoie s'il a bougé."""
    before = (row.theme, row.parent_key)
    if not place(tree, row, theme, parent_key) or before == (row.theme, row.parent_key):
        return False
    session.add(
        TriviaSubjectMove(
            key=row.key,
            from_theme=before[0],
            from_parent=before[1],
            to_theme=row.theme,
            to_parent=row.parent_key,
        )
    )
    return True


def merge(tree: Tree, row: TriviaSubject, into: TriviaSubject) -> None:
    """Réunit deux sujets (sans commit) : `row` devient un autre nom de `into`."""
    if row is into:
        return
    if into in [r for level in tree.below(row.key) for r in level]:
        into.parent_key = row.parent_key
    for child in tree.children(row.key):
        if child is not into:
            child.parent_key = into.key
    for alias in tree.aliases(row.key):
        alias.alias_of = into.key
    row.alias_of, row.parent_key = into.key, None
    for level in tree.below(into.key):
        for child in level:
            child.theme = into.theme


def rename(session: Session, tree: Tree, row: TriviaSubject, name: str) -> TriviaSubject:
    """Nouveau nom (sans commit) ; l'ancien reste reconnu. Déjà celui d'un autre sujet : les deux
    sont réunis."""
    key = key_of(name)
    if key == row.key:
        row.name = clean_name(name)
        return row
    found = tree.rows.get(key)
    if found is not None and found.alias_of == row.key:
        # Un de ses autres noms devient le principal.
        found.alias_of, found.name = None, clean_name(name)
        found.theme, found.parent_key = row.theme, row.parent_key
        found.personal, found.locked = row.personal, row.locked
        merge(tree, row, found)
        return found
    target = tree.get(key)
    if target is None:
        target = add(session, tree, clean_name(name), row.theme, row.personal)
        target.parent_key, target.locked = row.parent_key, row.locked
    merge(tree, row, target)
    return target


def add(session: Session, tree: Tree, name: str, theme: str, personal: bool) -> TriviaSubject:
    """Sujet `name`, créé s'il n'est pas déjà rangé."""
    found = tree.get(key_of(name))
    if found is not None:
        return found
    row = TriviaSubject(key=key_of(name), name=name, theme=theme, personal=personal, locked=False)
    session.add(row)
    tree.rows[row.key] = row
    return row


def alias(session: Session, tree: Tree, typed: str, row: TriviaSubject) -> None:
    key = key_of(typed)
    if key == row.key or key in tree.rows:
        return
    other = TriviaSubject(key=key, name=clean_name(typed), alias_of=row.key)
    session.add(other)
    tree.rows[key] = other


def written_name(proposed: str, typed: str) -> str:
    """Nom corrigé par l'IA, s'il est utilisable."""
    name = clean_name(proposed)
    return name if len(key_of(name)) >= 2 else clean_name(typed)


def _sort(
    session: Session, bank: Bank, typed: str, shown: Sequence[str], out: similar.AIRelated
) -> TriviaSubject:
    """Applique la réponse de l'IA (sans commit) ; renvoie le sujet qui sert pour `typed`.
    `shown` : clés des sujets numérotés dans la question posée."""
    tree = bank.tree

    def shown_key(number: int) -> str | None:
        return shown[number - 1] if 1 <= number <= len(shown) else None

    def ensure(key: str) -> TriviaSubject:
        """Ligne d'un sujet montré à l'IA, même si elle a oublié de le ranger."""
        return tree.get(key) or add(session, tree, bank.name(key) or key, bank.theme(key), False)

    # Les sujets d'avant le rangement d'abord : les autres peuvent aller dessous.
    moves = {key: m for m in out.moves if (key := shown_key(m.number)) is not None}
    fresh = [key for key in moves if tree.get(key) is None]
    for key in fresh:
        m, old = moves[key], bank.name(key) or key
        alias(
            session, tree, old, add(session, tree, written_name(m.name, old), m.theme, m.personal)
        )

    same = shown_key(out.same)
    row = tree.get(key_of(typed))
    is_new = row is None
    if row is None and same is not None:
        row = ensure(same)
        is_new = False
    if row is None:
        name = written_name(out.name, typed)
        is_new = tree.get(key_of(name)) is None
        row = add(session, tree, name, out.theme, out.personal)
    alias(session, tree, typed, row)

    members = [key for key in moves if moves[key].parent == similar.GROUP]
    group: TriviaSubject | None = None
    joins = out.parent == similar.GROUP and not row.personal
    if key_of(out.group) and len(members) + joins >= 2:
        group = add(session, tree, clean_name(out.group), out.theme, False)

    def parent_of(number: int) -> str | None:
        if number == similar.GROUP:
            return group.key if group is not None else None
        if number == similar.ASKED:
            return row.key
        found = shown_key(number)
        return ensure(found).key if found is not None else None

    if is_new:
        place(tree, row, out.theme, parent_of(out.parent))
    moved = 0
    for key, m in moves.items():
        target = tree.get(key)
        if target is None or target.locked or target is row or target.personal:
            continue
        if key in fresh:
            place(tree, target, m.theme, parent_of(m.parent))
        elif moved < MAX_MOVES:
            moved += move(session, tree, target, m.theme, parent_of(m.parent))
    return row


def place_text(bank: Bank, key: str, numbers: dict[str, int]) -> str:
    """Place d'un sujet, telle qu'elle est dite à l'IA."""
    row = bank.tree.get(key)
    if row is None:
        return "à ranger"
    parts = [row.theme]
    if row.parent_key in numbers:
        parts.append(f"sous {numbers[row.parent_key]}")
    if row.locked:
        parts.append("fixé")
    return ", ".join(parts)


@dataclass
class Adopted:
    """Sujet qui sert pour ce qui a été tapé, et questions qu'il vient de recevoir."""

    name: str
    reused: int = 0
    # Sujets d'où viennent les questions reprises.
    sources: list[str] = field(default_factory=list)


def _candidates(
    session: Session, exclude: set[int], close: set[int], wanted: set[str]
) -> list[tuple[int, str]]:
    """Questions à faire relire : celles des sujets proches d'abord, puis celles, de toute la
    banque, qui contiennent le plus de mots cherchés."""
    rows = session.execute(
        select(
            TriviaQuestion.id,
            TriviaQuestion.question,
            TriviaQuestion.choices,
            TriviaQuestion.correct_index,
            TriviaQuestion.topic,
        ).where(TriviaQuestion.status == "active")
    )
    scored = []
    for qid, question, choices, right, topic in rows:
        if qid in exclude:
            continue
        # La bonne réponse fait partie du sujet (« Quel volcan… ? » → « Le Vésuve »).
        answer = "" if choices == ["Vrai", "Faux"] else f" (réponse : {choices[right]})"
        text = f"{question}{answer}"
        score = similar.word_score(f"{text} {topic}", wanted)
        if qid in close or score:
            scored.append((qid not in close, -score, qid, text))
    return [(qid, text) for _, _, qid, text in sorted(scored)[: similar.MAX_CANDIDATES]]


async def adopt(session: Session, user_id: int, typed: str, ai: Provider) -> Adopted:
    """Corrige et range un sujet tapé, puis lui rattache les questions déjà en banque qui lui
    conviennent. Rien n'est écrit par l'IA ici. Lève Refused ou AIError."""
    bank = Bank(session)
    tree = bank.tree
    key = tree.canonical(key_of(typed))
    asked = bank.name(key) or clean_name(typed)
    words = similar.stems([asked])

    def rank(k: str) -> tuple[bool, int, int]:
        # Ceux qui partagent un mot, puis ceux à ranger : la liste montrée à l'IA est limitée.
        return tree.get(k) is not None, -len(bank.questions(k)), 0

    # Un sujet personnel n'est montré ni proposé à personne d'autre.
    others = [k for k in bank.keys() if k != key and not ((r := tree.get(k)) and r.personal)]
    others.sort(key=lambda k: (-similar.word_score(bank.name(k) or "", words), *rank(k)))
    others = others[: similar.MAX_SUBJECTS]
    numbers = {k: n for n, k in enumerate(others, 1)}
    listed = [(bank.name(k) or k, place_text(bank, k, numbers)) for k in others]
    session.commit()  # rend la connexion à la base pendant l'attente de l'IA
    out = await similar.find_related(ai, asked, listed)

    for attempt in range(2):
        bank = Bank(session)  # relu : un autre compte a pu ranger pendant l'attente
        try:
            row = _sort(session, bank, typed, others, out)
            name, target = row.name, row.key
            session.commit()
            break
        except IntegrityError:
            session.rollback()  # même sujet ajouté au même moment : il est maintenant connu
            if attempt:
                raise
    bank = Bank(session)
    related = {bank.tree.canonical(others[n]) for n in similar.numbers(out.related, len(others))}
    if out.same:
        related |= {
            bank.tree.canonical(others[n]) for n in similar.numbers([out.same], len(others))
        }
    related.discard(target)
    close = {qid for k in related for qid in bank.questions(k)}
    already = set(bank.questions(target))
    wanted = similar.stems([name, asked, *out.keywords])
    candidates = _candidates(session, already, close, wanted)
    session.commit()
    kept = await similar.fitting(ai, name, [text for _, text in candidates])
    ids = [candidates[n][0] for n in kept]
    linked = link_questions(session, user_id, ids, name)
    taken = set(ids)
    sources = [
        bank.name(k) or k
        for k in bank.keys()
        if k != target
        and not ((r := bank.tree.get(k)) and r.personal)
        and taken & set(bank.questions(k))
    ]
    return Adopted(name, linked, sources[:5])


# --- Administration -----------------------------------------------------------------------


def undo(session: Session, done: TriviaSubjectMove) -> None:
    """Remet un sujet où il était avant que l'IA le déplace, et le fixe (sans commit)."""
    tree = Tree(session)
    row = tree.get(done.key)
    if row is not None:
        if not place(tree, row, done.from_theme, done.from_parent):
            place(tree, row, done.from_theme, None)
        row.locked = True
    session.delete(done)


def detach(session: Session, other: TriviaSubject) -> None:
    """Un autre nom redevient un sujet à part, avec les questions écrites sous ce nom (sans
    commit) ; fixé, l'IA ne le réunit plus."""
    row = session.get(TriviaSubject, other.alias_of) if other.alias_of else None
    if row is not None:
        other.theme, other.parent_key, other.personal = row.theme, row.parent_key, row.personal
    other.alias_of, other.locked = None, True
