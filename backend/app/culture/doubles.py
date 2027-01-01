"""« Chercher les doubles » (CUL-31) : compare entre elles les questions déjà en banque, à la
demande de l'administrateur et avec son IA. Mêmes règles que pour une question nouvelle
(`twins.py`) : quasi identiques, la plus jouée reste et l'autre est mise de côté (jamais effacée) ;
même chose à deviner sous une autre forme, les deux restent mais jamais dans la même partie.

L'IA donne sa confiance pour chaque paire. À partir du niveau réglé par l'administrateur
(`twins.auto_level`), c'est fait d'office ; en dessous, rien ne change et la paire attend sa
décision (`pairs.py`).

Les questions sans tags en reçoivent d'abord. Puis chaque question jamais comparée (`compared`)
l'est à ses voisines ; sans voisine, aucun appel. Tourne en arrière-plan, gardé en mémoire ; chaque
lot est enregistré tout de suite : après une panne, le travail reprend où il en était.
"""

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider, generate
from app.ai.routes import log_ai_failure
from app.culture import lots, tagging, twins
from app.culture import pairs as pairs_
from app.culture.generate import clean_tags
from app.models import TriviaQuestion, TriviaTwin
from app.usage import meter

logger = logging.getLogger(__name__)

# Questions comparées par appel, chacune à `twins.MAX_NEIGHBOURS` voisines au plus.
BATCH = 8
# Jetons moyens d'un appel (entrée, sortie), pour l'estimation.
TOKENS = (3_800.0, 600.0)


@dataclass
class DoublesJob:
    total: int
    step: Literal["tags", "compare"] = "tags"
    done: int = 0
    # Questions mises de côté, et paires gardées mais plus jamais jouées ensemble.
    retired: int = 0
    linked: int = 0
    # Paires laissées à la décision de l'administrateur.
    waiting: int = 0
    status: Literal["running", "done", "failed"] = "running"
    error: str | None = None
    note: str | None = None
    # Référence gardée : asyncio ne retient pas lui-même les tâches en cours.
    task: asyncio.Task[None] | None = None


class _Current:
    job: DoublesJob | None = None


current = _Current()


def running() -> bool:
    return current.job is not None and current.job.status == "running"


def waiting(session: Session) -> int:
    """Questions en service jamais comparées au reste de la banque."""
    q = TriviaQuestion
    stmt = select(func.count(q.id)).where(q.status == "active", q.compared.is_(False))
    return session.scalar(stmt) or 0


def in_service(session: Session) -> int:
    """Questions en service, comparées ou non : l'avancement se lit sur toute la banque."""
    q = TriviaQuestion
    return session.scalar(select(func.count(q.id)).where(q.status == "active")) or 0


def start(
    factory: Callable[[], Session], user_id: int, tagger: Provider, judge: Provider
) -> DoublesJob:
    """Lance le travail (depuis la boucle asyncio de l'API), ou rend celui en cours."""
    if current.job is not None and current.job.status == "running":
        return current.job
    with factory() as session:
        job = DoublesJob(total=tagging.untagged(session))
    current.job = job
    job.task = asyncio.create_task(_run(factory, user_id, job, tagger, judge))
    return job


@dataclass
class _Bank:
    """La banque au début du travail. Une question ajoutée depuis a été comparée en entrant."""

    rows: Sequence[Any]
    nearby: twins.Nearby
    # Paires déjà demandées, et questions mises de côté pendant le travail.
    asked: set[frozenset[int]] = field(default_factory=set)
    gone: set[int] = field(default_factory=set)

    def neighbours(self, i: int) -> list[int]:
        """Voisines à comparer à la question `i`, sans les paires déjà jugées."""
        one = self.rows[i]
        found = self.nearby.of(
            i,
            (
                j
                for j, other in enumerate(self.rows)
                if j != i
                and j not in self.gone
                and frozenset((i, j)) not in self.asked
                # Liées quand l'une a été comparée, ou remise en service par l'administrateur.
                and not (one.fact and one.fact == other.fact and (one.compared or other.compared))
            ),
        )
        self.asked.update(frozenset((i, j)) for j in found)
        return found


async def _read(session: Session) -> _Bank:
    q = TriviaQuestion
    stmt = select(q.id, q.compared, *twins.COMPARED).where(q.status == "active").order_by(q.id)
    rows = session.execute(stmt).all()
    place = {row.id: i for i, row in enumerate(rows)}
    known = session.execute(select(TriviaTwin.question_id, TriviaTwin.kept_id)).all()
    asked = {frozenset((place[a], place[b])) for a, b in known if a in place and b in place}
    return _Bank(rows, await asyncio.to_thread(twins.Nearby, rows), asked)


async def _compare(
    session: Session, judge: Provider, bank: _Bank, batch: Sequence[int], job: DoublesJob
) -> None:
    near = await asyncio.to_thread(
        lambda: {i: js for i in batch if i not in bank.gone and (js := bank.neighbours(i))}
    )
    pairs: list[twins.AITwin] = []
    tags: list[twins.AITags] = []
    places = sorted({*near, *(j for js in near.values() for j in js)})
    number = {place: n for n, place in enumerate(places, 1)}
    asked = {number[i]: [number[j] for j in js] for i, js in near.items()}
    if asked:
        prompt = twins.twins_prompt([bank.rows[p] for p in places], asked)
        session.commit()  # rend la connexion à la base pendant l'attente de l'IA
        try:
            with meter.context(purpose="culture"):
                out = await generate(judge, twins.TWINS_SYSTEM, prompt, twins.AITwins)
        except BaseException:
            # Jamais jugées : à redemander si le lot est relancé.
            bank.asked.difference_update(frozenset((i, j)) for i, js in near.items() for j in js)
            raise
        pairs, tags = out.pairs, out.tags
    q = TriviaQuestion
    ids = [bank.rows[p].id for p in places]
    # Relues : modifiées ou retirées pendant l'attente, elles ne sont plus celles qui sont jugées.
    stmt = select(q).where(q.id.in_(ids)).execution_options(populate_existing=True)
    fresh = {r.id: r for r in session.scalars(stmt)}
    shown = {
        n: row
        for p, n in number.items()
        if (row := fresh.get(bank.rows[p].id)) is not None
        and row.status == "active"
        and row.question == bank.rows[p].question
    }
    for item in tags:
        if (row := shown.get(item.number)) is not None and not row.tags:
            row.tags = clean_tags(item.tags)
    auto = twins.auto_level(session)
    seen: set[frozenset[int]] = set()
    gone: list[int] = []
    # Les moins sûres d'abord : une question retirée ensuite laisse ses autres paires à décider.
    for pair in sorted(pairs, key=lambda p: p.confidence):
        n, m = pair.number, pair.same_as
        # Seulement les paires demandées, une fois : un numéro inventé ne retire rien.
        if (m not in asked.get(n, ()) and n not in asked.get(m, ())) or frozenset((n, m)) in seen:
            continue
        seen.add(frozenset((n, m)))
        one, two = shown.get(n), shown.get(m)
        if one is None or two is None or "active" != one.status or "active" != two.status:
            continue
        if not twins.likely(one, two, pair.confidence):
            continue
        kept, double = sorted((one, two), key=lambda r: (-r.served, r.id))
        found = TriviaTwin(
            question_id=double.id,
            kept_id=kept.id,
            identical=pair.identical and one.kind == two.kind,
            confidence=min(100, max(0, pair.confidence)),
            status="waiting",
        )
        session.add(found)
        if auto is None or found.confidence < auto:
            job.waiting += 1
            continue
        twins.join(session, one, two)
        if found.identical:
            logger.info("Question en double mise de côté : n° %s (= n° %s)", double.id, kept.id)
            double.status, found.status = twins.SET_ASIDE, "retired"
            bank.gone.add(places[(n if double is one else m) - 1])
            job.retired += 1
            gone.append(double.id)
        else:
            found.status = "linked"
            job.linked += 1
    session.flush()
    # Une fois toutes les paires du lot enregistrées : celles déjà jugées ne sont pas refaites.
    for i in gone:
        job.waiting += pairs_.pass_on(session, i)
    session.execute(
        update(q)
        .where(q.id.in_([bank.rows[i].id for i in batch]))
        .values(compared=True)
        .execution_options(synchronize_session=False)
    )
    session.commit()


async def _run(
    factory: Callable[[], Session],
    user_id: int,
    job: DoublesJob,
    tagger: Provider,
    judge: Provider,
) -> None:
    ai = tagger
    try:
        with factory() as session:
            ids = tagging.ids_without_tags(session)
            await lots.run(
                ids, tagging.BATCH, tagger, lambda lot: tagging.tag(session, tagger, lot), job
            )
            ai = judge
            bank = await _read(session)
            todo = [i for i, row in enumerate(bank.rows) if not row.compared]
            job.step, job.done, job.total = "compare", 0, len(todo)
            await lots.run(
                todo, BATCH, judge, lambda lot: _compare(session, judge, bank, lot, job), job
            )
        job.status = "done"
        return
    except AIError as exc:
        log_ai_failure(exc, ai, user_id, "recherche des questions en double")
        job.error = str(exc)
    except Exception:
        logger.exception("Recherche des questions en double")
        job.error = "Erreur interne pendant la comparaison des questions."
    job.status = "failed"
