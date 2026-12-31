"""Import d'un compte depuis une autre instance (DEP-14) : tout suit, rien n'est écrasé."""

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import JSON, Engine, create_engine, func, make_url, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import transfer as tr
from app.db import Base
from app.models import (
    AIConnection,
    AIRole,
    AIUsage,
    AssistantMessage,
    AuthSession,
    Chunk,
    CoachSession,
    CoachTurn,
    Course,
    CourseLevel,
    CoursePaper,
    Document,
    Exercise,
    ExerciseFile,
    ExerciseMessage,
    Flashcard,
    FlashcardState,
    Lesson,
    LessonPaper,
    LessonProgress,
    MemoryNote,
    Mistake,
    Module,
    Paper,
    Suggestion,
    TriviaAnswer,
    TriviaQuestion,
    TriviaQuiz,
    User,
    UserBadge,
    XPEvent,
)
from app.usage.service import summary

ME = "moi@example.com"
FRIEND = "pote@example.com"
T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
BLOCKS = [{"type": "text", "markdown": "Écrit sur la staging."}]


def at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def _engine(suffix: str) -> Engine:
    """Une base par instance : deux SQLite en mémoire, ou deux bases du même PostgreSQL."""
    url = os.environ.get("TEST_DATABASE_URL", "sqlite://")
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    name = f"{make_url(url).database}_{suffix}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    return create_engine(make_url(url).set(database=name))


@pytest.fixture
def staging() -> Iterator[Engine]:
    engine = _engine("staging")
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def prod() -> Iterator[Engine]:
    engine = _engine("prod")
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


def _user(s: Session, email: str) -> User:
    user = User(email=email, password_hash=f"mdp-{email}")
    s.add(user)
    s.flush()
    return user


def _course(
    s: Session,
    user: User,
    title: str,
    created: datetime,
    lessons: tuple[str, ...] = ("Le courant", "La tension"),
    written: int = 0,
) -> Course:
    """Cours d'un niveau et d'un module ; les `written` premières leçons sont écrites."""
    course = Course(
        user_id=user.id,
        topic=title,
        level="debutant",
        title=title,
        description="…",
        provider="fake",
        created_at=created,
    )
    level = CourseLevel(position=0, level="debutant", title="Bases", status="ready")
    module = Module(position=0, title="Premier module", course_level=level)
    module.lessons = [
        Lesson(
            position=i,
            title=name,
            summary="…",
            **({"blocks": BLOCKS, "generated_at": created} if i < written else {}),
        )
        for i, name in enumerate(lessons)
    ]
    course.levels, course.modules = [level], [module]
    s.add(course)
    s.flush()
    return course


def _fill_prod(engine: Engine) -> None:
    """La prod : mon compte (vide) et celui d'un ami, avec un cours et de l'XP."""
    with Session(engine) as s:
        friend, me = _user(s, FRIEND), _user(s, ME)
        s.add(AIConnection(user_id=me.id, kind="gemini", model="m", secret="chiffré-prod"))
        course = _course(s, friend, "Cours de l'ami", at(1), written=1)
        lesson = course.modules[0].lessons[0]
        s.add_all(
            [
                LessonProgress(
                    user_id=friend.id, lesson_id=lesson.id, score_correct=3, score_total=4
                ),
                XPEvent(user_id=friend.id, day="2026-12-01", amount=10, reason="lesson"),
            ]
        )
        s.commit()


def _dump(engine: Engine, only_user: str | None = None) -> dict[str, list[Any]]:
    """Contenu de la base ; `only_user` : seulement les lignes de ce compte."""
    with Session(engine) as s:
        user = s.scalar(select(User.id).where(User.email == only_user)) if only_user else None
        return {
            t.name: [
                tuple(r)
                for r in s.execute(
                    select(t).where(t.c.user_id == user) if user else select(t)
                ).all()
            ]
            for t in Base.metadata.sorted_tables
            if not only_user or "user_id" in t.c
        }


# --- Aucune table oubliée ---------------------------------------------------------------------

# Colonnes JSON sans identifiant : recopiées telles quelles.
PLAIN_JSON = {
    ("course_levels", "notions"),
    ("course_levels", "path"),
    ("modules", "objectives"),
    ("modules", "similar_to"),  # numéros de Course.regeneration, pas des ids
    ("lessons", "blocks"),
    ("lessons", "review"),
    ("lessons", "notions"),
    ("lesson_adaptations", "blocks"),
    ("papers", "authors"),
    ("mistakes", "block"),
    ("trivia_questions", "choices"),
    ("trivia_questions", "more_topics"),
    ("trivia_questions", "tags"),
    ("trivia_quizzes", "levels"),
    ("workshops", "estimate"),
    ("workshops", "steps"),
    ("coach_sessions", "sheet_doc"),
    ("coach_sessions", "mini"),
    ("coach_turns", "blocks"),
    ("coach_turns", "suggestions"),
    ("coach_turns", "results"),
    ("exercise_messages", "tools"),
}


def test_every_table_has_an_import_rule() -> None:
    """Nouvelle table : dire dans app/transfer.py comment l'importer (RULES), ou pourquoi elle ne
    l'est pas (SKIPPED). Nouvelle colonne avec des identifiants hors clé étrangère : la traduire."""
    known = [set(tr.RULES), set(tr.SKIPPED), tr.SPECIAL]
    assert set().union(*known) == set(Base.metadata.tables)
    assert sum(map(len, known)) == len(Base.metadata.tables)
    for table in Base.metadata.sorted_tables:
        if table.name in tr.SKIPPED:
            continue
        rule = tr.RULES.get(table.name)
        for column in table.columns:
            where = (table.name, column.name)
            if isinstance(column.type, JSON):
                assert (where in PLAIN_JSON) != (column.name in tr.JSON_IDS.get(table.name, {})), (
                    where
                )
            elif column.name.endswith("_id") and not column.foreign_keys:
                assert where == ("papers", "external_id") or (rule and column.name in rule.loose), (
                    where
                )
        for name in (*rule.key, *rule.required, *rule.loose) if rule else ():
            assert name in table.c, (table.name, name)


# --- Un cours commencé sur la staging ---------------------------------------------------------


def _fill_staging(engine: Engine) -> None:
    with Session(engine) as s:
        me, tester = _user(s, ME), _user(s, "test@example.com")
        s.add(AuthSession(token_hash="x", user_id=me.id, expires_at=at(999)))
        connection = AIConnection(user_id=me.id, kind="claude", model="m", secret="chiffré-staging")
        s.add(connection)
        doc = Document(user_id=me.id, filename="cours.pdf", kind="pdf", size=3, created_at=at(2))
        doc.chunks = [Chunk(position=i, text=f"Passage {i}") for i in range(3)]
        paper = Paper(
            source="arxiv", external_id="1", title="P", authors=["A"], abstract="…", url="u"
        )
        s.add_all([doc, paper])
        course = _course(s, me, "L'électricité", at(3), written=2)
        s.add(AIRole(user_id=me.id, role="main", connection_id=connection.id))
        first, second = course.modules[0].lessons
        first.sources = [{"document_id": doc.id, "filename": "cours.pdf", "page": 1}]
        course.documents = [doc]
        course.papers = [CoursePaper(paper_id=paper.id, position=0)]
        first.papers = [LessonPaper(paper_id=paper.id, position=0, reason="…")]
        course.share_token = "jeton"
        course.ai_options = {"main": {"connection_id": connection.id}, "review_auto": False}
        course.sources_ranking = {
            "items": [{"key": f"paper:{paper.id}"}, {"key": f"document:{doc.id}"}],
            "by": "IA",
        }
        course.regeneration = {"parts": [{"n": 1}], "done": {str(me.id): [1], str(tester.id): [1]}}
        card = Flashcard(course_id=course.id, lesson_id=first.id, front="U ?", back="RI")
        coach = CoachSession(
            user_id=me.id,
            course_id=course.id,
            level_id=course.levels[0].id,
            plan=[{"lesson_id": second.id, "priority": "essentiel", "reason": "…"}],
            covered=[first.id],
            ai_connection_id=connection.id,
            ai_model="m",
        )
        coach.turns = [CoachTurn(role="assistant", content="Bonjour", lesson_ids=[second.id])]
        one = Exercise(course_id=course.id, user_id=me.id, title="Ex 1", created_at=at(4))
        s.add_all([card, coach, one])
        s.flush()
        two = Exercise(
            course_id=course.id, user_id=me.id, title="Ex 2", follows_id=one.id, created_at=at(5)
        )
        question = TriviaQuestion(
            theme="science",
            difficulty=1,
            kind="qcm",
            question="?",
            choices=["a", "b"],
            correct_index=0,
            explanation="…",
            fingerprint="f1",
            created_by=tester.id,
        )
        s.add_all([two, question])
        s.flush()
        quiz = TriviaQuiz(user_id=me.id, kind="mix", day="2026-12-01", question_ids=[question.id])
        s.add(quiz)
        s.flush()
        for user in (me, tester):
            s.add(
                LessonProgress(user_id=user.id, lesson_id=first.id, score_correct=4, score_total=5)
            )
            s.add(XPEvent(user_id=user.id, day="2026-12-01", amount=20, reason="lesson"))
        s.add_all(
            [
                FlashcardState(user_id=me.id, card_id=card.id, due_at=at(100)),
                Mistake(
                    user_id=me.id,
                    lesson_id=first.id,
                    block_key="2",
                    block={"q": 1},
                    due="2026-12-02",
                ),
                UserBadge(user_id=me.id, code="premier-pas"),
                MemoryNote(user_id=me.id, kind="skill", text="Aime les schémas", source="user"),
                MemoryNote(user_id=None, kind="pedagogy", text="Commune", source="suggestion"),
                AssistantMessage(user_id=me.id, role="user", content="Global"),
                AssistantMessage(
                    user_id=me.id, course_id=course.id, role="user", content="Du cours"
                ),
                AIUsage(
                    user_id=me.id,
                    provider_kind="claude",
                    model="m",
                    course_id=course.id,
                    level_id=course.levels[0].id,
                    connection_id=connection.id,
                    cost_usd=0.5,
                    cost_source="share",
                    paid_by_id=tester.id,
                    context_kind="course",
                    context_id=course.id,
                ),
                TriviaAnswer(
                    user_id=me.id,
                    quiz_id=quiz.id,
                    question_id=question.id,
                    choice=0,
                    correct=True,
                    first=True,
                ),
                ExerciseFile(
                    exercise_id=two.id,
                    user_id=me.id,
                    role="travail",
                    filename="a.txt",
                    kind="texte",
                    media_type="text/plain",
                    size=2,
                    data=b"\x00\x01",
                ),
                ExerciseMessage(exercise_id=two.id, user_id=me.id, role="user", content="Aide"),
            ]
        )
        # Suivi par moi, mais écrit par un autre compte de la staging : pas importé.
        other = _course(s, tester, "Cours de test", at(6), written=1)
        lesson = other.modules[0].lessons[0]
        s.add(LessonProgress(user_id=me.id, lesson_id=lesson.id, score_correct=1, score_total=1))
        s.add(AssistantMessage(user_id=me.id, course_id=other.id, role="user", content="Perdu"))
        s.commit()


def test_a_course_started_on_staging_arrives_with_everything(staging: Engine, prod: Engine) -> None:
    _fill_prod(prod)
    _fill_staging(staging)
    before, friend = _dump(staging), _dump(prod, FRIEND)

    report = tr.transfer(staging, prod, "Moi@Example.com")

    assert report.new_courses == ["L'électricité"]
    assert report.dropped == {"lesson_progress": 1, "assistant_messages": 1}
    assert _dump(staging) == before  # seulement lue
    assert _dump(prod, FRIEND) == friend
    with Session(prod) as s:
        me = s.scalars(select(User).where(User.email == ME)).one()
        assert s.scalar(select(func.count()).select_from(User)) == 2
        assert me.password_hash == f"mdp-{ME}"
        course = s.scalars(select(Course).where(Course.user_id == me.id)).one()
        level, module = course.levels[0], course.modules[0]
        first, second = module.lessons
        assert module.level_id == level.id
        assert [le.blocks for le in (first, second)] == [BLOCKS, BLOCKS]
        doc, paper = course.documents[0], course.papers[0].paper
        assert doc.user_id == me.id and [c.text for c in doc.chunks][-1] == "Passage 2"
        assert first.sources == [{"document_id": doc.id, "filename": "cours.pdf", "page": 1}]
        assert first.papers[0].paper_id == paper.id
        assert course.share_token is None
        assert course.ai_options == {"main": None, "review_auto": False}
        assert course.sources_ranking is not None and course.regeneration is not None
        assert [i["key"] for i in course.sources_ranking["items"]] == [
            f"paper:{paper.id}",
            f"document:{doc.id}",
        ]
        assert course.regeneration["done"] == {str(me.id): [1]}
        progress = s.scalars(select(LessonProgress).where(LessonProgress.user_id == me.id)).one()
        assert (progress.lesson_id, progress.score_correct) == (first.id, 4)
        card = s.scalars(select(Flashcard)).one()
        assert (card.course_id, card.lesson_id, card.user_id) == (course.id, first.id, None)
        assert s.scalars(select(FlashcardState)).one().card_id == card.id
        assert s.scalars(select(Mistake)).one().lesson_id == first.id
        coach = s.scalars(select(CoachSession)).one()
        assert coach.plan is not None and coach.plan[0]["lesson_id"] == second.id
        assert (coach.covered, coach.level_id) == ([first.id], level.id)
        assert (coach.ai_connection_id, coach.ai_model) == (None, None)
        assert coach.turns[0].lesson_ids == [second.id]
        one, two = s.scalars(select(Exercise).order_by(Exercise.title))
        assert two.follows_id == one.id
        assert s.scalars(select(ExerciseFile)).one().data == b"\x00\x01"
        assert s.scalars(select(ExerciseMessage)).one().exercise_id == two.id
        messages = s.scalars(select(AssistantMessage).order_by(AssistantMessage.id)).all()
        assert [(m.content, m.course_id) for m in messages] == [
            ("Global", None),
            ("Du cours", course.id),
        ]
        usage = s.scalars(select(AIUsage)).one()
        assert (usage.course_id, usage.level_id, usage.connection_id) == (
            course.id,
            level.id,
            None,
        )
        # Payé par un ami là-bas : reste « offert », sans désigner un autre compte d'ici.
        assert (usage.paid_by_id, usage.context_id) == (None, None)
        assert summary(s, usage.user_id).total.offered_usd == 0.5
        question = s.scalars(select(TriviaQuestion)).one()
        assert question.created_by is None
        quiz = s.scalars(select(TriviaQuiz)).one()
        assert quiz.question_ids == [question.id]
        assert s.scalars(select(TriviaAnswer)).one().quiz_id == quiz.id
        assert [n.text for n in s.scalars(select(MemoryNote))] == ["Aime les schémas"]
        # Clés d'IA d'ici gardées, sessions non reprises.
        assert [c.secret for c in s.scalars(select(AIConnection))] == ["chiffré-prod"]
        assert s.scalars(select(AuthSession)).all() == []
        # Colonne JSON vide : NULL en base (les requêtes « pas encore écrite » en dépendent).
        assert s.scalar(select(func.count()).where(Course.kept_modules.is_(None))) == 2


def test_importing_twice_adds_nothing(staging: Engine, prod: Engine) -> None:
    _fill_prod(prod)
    _fill_staging(staging)
    tr.transfer(staging, prod, ME)
    before = _dump(prod)

    report = tr.transfer(staging, prod, ME)

    assert (report.added, report.filled, report.kept) == ({}, {}, {})
    assert "Rien à ajouter" in tr.describe(report)
    assert _dump(prod) == before


def test_dry_run_shows_the_report_and_writes_nothing(staging: Engine, prod: Engine) -> None:
    _fill_prod(prod)
    _fill_staging(staging)
    before = _dump(prod)

    report = tr.transfer(staging, prod, ME, dry=True)

    assert "L'électricité" in tr.describe(report)
    assert report.added["lessons"] == 2
    assert _dump(prod) == before


def test_unknown_account_is_refused_and_another_address_can_receive(
    staging: Engine, prod: Engine
) -> None:
    _fill_prod(prod)
    with Session(staging) as s:
        _course(s, _user(s, "test@example.com"), "Essai", at(3))
        s.commit()
    with pytest.raises(tr.TransferError, match="introuvable ici"):
        tr.transfer(staging, prod, "test@example.com")
    with pytest.raises(tr.TransferError, match="introuvable sur l'autre"):
        tr.transfer(staging, prod, ME)

    tr.transfer(staging, prod, "test@example.com", ME)

    with Session(prod) as s:
        course = s.scalars(select(Course).where(Course.title == "Essai")).one()
        assert course.user_id == s.scalar(select(User.id).where(User.email == ME))


# --- Cours présent des deux côtés -------------------------------------------------------------


def _progress(s: Session, user: User, lesson: Lesson, correct: int) -> None:
    s.add(
        LessonProgress(user_id=user.id, lesson_id=lesson.id, score_correct=correct, score_total=5)
    )


def test_a_course_edited_on_staging_replaces_the_older_version(
    staging: Engine, prod: Engine
) -> None:
    """La staging partait d'une copie de la prod : même cours, modifié et avancé là-bas."""
    old, recent = [{"type": "text", "markdown": "Avant."}], [{"type": "text", "markdown": "Prod."}]
    with Session(prod) as s:
        friend, me = _user(s, FRIEND), _user(s, ME)
        course = _course(s, me, "L'électricité", at(3), ("A", "B", "C", "Prod"), written=3)
        a, b, c, _ = course.modules[0].lessons
        a.blocks = old
        b.blocks, b.generated_at = recent, at(90)  # réécrite en prod après la staging
        c.blocks = old
        paper = Paper(source="x", external_id="1", title="P", authors=[], abstract="", url="u")
        s.add(paper)
        s.flush()
        a.papers = [LessonPaper(paper_id=paper.id, position=0, reason="ancienne version")]
        for user in (friend, me):
            _progress(s, user, a, 2)
        _progress(s, me, b, 5)
        s.commit()
        friend_before = _dump(prod, FRIEND)
    with Session(staging) as s:
        me = _user(s, ME)
        course = _course(s, me, "L'électricité", at(3), ("A", "B", "C"), written=3)
        a, b, c = course.modules[0].lessons
        a.generated_at = at(60)
        # Suggestion appliquée : le contenu change, pas la date de la leçon.
        s.add(
            Suggestion(
                user_id=me.id,
                lesson_id=c.id,
                kind="content",
                text="…",
                status="accepted",
                reviewed_at=at(50),
                apply_status="applied",
            )
        )
        course.brief = "Avec plus d'exemples"
        for lesson, score in ((a, 4), (b, 3), (c, 5)):
            _progress(s, me, lesson, score)
        s.commit()

    report = tr.transfer(staging, prod, ME)

    assert report.completed_courses == ["L'électricité"]
    assert report.updated == {"lessons": 2, "lesson_progress": 2}
    assert _dump(prod, FRIEND) == friend_before
    with Session(prod) as s:
        course = s.scalars(select(Course)).one()
        lessons = course.modules[0].lessons
        # B reste celle de la prod (plus récente), et la leçon qui n'existe que là reste.
        assert [le.blocks for le in lessons] == [BLOCKS, recent, BLOCKS, None]
        assert lessons[0].papers == []
        mine = select(LessonProgress).where(LessonProgress.user_id == course.user_id)
        scores = {p.lesson_id: p.score_correct for p in s.scalars(mine)}
        # Meilleur score gardé, d'où qu'il vienne.
        assert [scores.get(le.id) for le in lessons] == [4, 5, 5, None]

    again = tr.transfer(staging, prod, ME)
    assert again.changes() == 0


def test_empty_lessons_are_filled_and_new_ones_added(staging: Engine, prod: Engine) -> None:
    with Session(prod) as s:
        _course(s, _user(s, ME), "L'électricité", at(3), ("A", "B"), written=1)
        s.commit()
    with Session(staging) as s:
        _course(s, _user(s, ME), "L'électricité", at(3), ("A", "B", "C"), written=3)
        s.commit()

    report = tr.transfer(staging, prod, ME)

    assert (report.filled["lessons"], report.added["lessons"]) == (1, 1)
    with Session(prod) as s:
        lessons = s.scalars(select(Course)).one().modules[0].lessons
        assert [(le.title, le.blocks) for le in lessons] == [(t, BLOCKS) for t in "ABC"]


@pytest.mark.parametrize("staging_newer", [True, False])
def test_a_regenerated_course_keeps_both_versions_once(
    staging: Engine, prod: Engine, staging_newer: bool
) -> None:
    for engine, name, minute in (
        (prod, "Version prod", 10),
        (staging, "Version staging", 60 if staging_newer else 5),
    ):
        with Session(engine) as s:
            me = _user(s, ME)
            course = _course(s, me, "L'électricité", at(3), (name,), written=1)
            lesson = course.modules[0].lessons[0]
            lesson.generated_at = at(minute)
            _progress(s, me, lesson, 4)
            s.commit()

    assert len(tr.transfer(staging, prod, ME).separate_courses) == 1
    assert tr.transfer(staging, prod, ME).changes() == 0

    with Session(prod) as s:
        plans = {c.modules[0].lessons[0].title: c.title for c in s.scalars(select(Course))}
        assert s.scalar(select(func.count()).select_from(LessonProgress)) == 2
    new, old = "L'électricité", "L'électricité (version d'avant)"
    assert plans == {
        "Version staging": new if staging_newer else old,
        "Version prod": old if staging_newer else new,
    }


def test_a_session_continued_on_staging_is_resumed(staging: Engine, prod: Engine) -> None:
    for engine, turns in ((prod, 1), (staging, 3)):
        with Session(engine) as s:
            me = _user(s, ME)
            _user(s, FRIEND)
            course = _course(s, me, "L'électricité", at(3), written=1)
            coach = CoachSession(
                user_id=me.id,
                course_id=course.id,
                created_at=at(4),
                updated_at=at(4 + turns),
                answered=turns,
            )
            coach.turns = [
                CoachTurn(role="assistant", content=f"{i}", created_at=at(5 + i))
                for i in range(turns)
            ]
            s.add(coach)
            s.commit()

    assert tr.transfer(staging, prod, ME).updated == {"coach_sessions": 1}

    with Session(prod) as s:
        coach = s.scalars(select(CoachSession)).one()
        assert (coach.answered, [t.content for t in coach.turns]) == (3, ["0", "1", "2"])


def test_a_level_not_planned_yet_here_gets_its_plan(staging: Engine, prod: Engine) -> None:
    for engine, planned in ((prod, False), (staging, True)):
        with Session(engine) as s:
            course = _course(s, _user(s, ME), "L'électricité", at(3))
            level = CourseLevel(
                position=1,
                level="expert",
                title="Expert",
                status="ready" if planned else "failed",
                error=None if planned else "IA indisponible",
            )
            course.levels.append(level)
            if planned:
                course.modules.append(
                    Module(
                        position=0,
                        title="Maxwell",
                        course_level=level,
                        lessons=[Lesson(position=0, title="Champs", summary="…")],
                    )
                )
            s.commit()

    tr.transfer(staging, prod, ME)

    with Session(prod) as s:
        level = s.scalars(select(CourseLevel).where(CourseLevel.title == "Expert")).one()
        assert (level.status, level.error) == ("ready", None)
        assert [m.lessons[0].title for m in level.modules] == ["Champs"]


def test_daily_quiz_already_done_here_stays_the_only_one(staging: Engine, prod: Engine) -> None:
    for engine, correct in ((prod, 7), (staging, 3)):
        with Session(engine) as s:
            quiz = TriviaQuiz(
                user_id=_user(s, ME).id,
                kind="daily",
                day="2026-12-01",
                question_ids=[],
                correct=correct,
            )
            s.add(quiz)
            s.commit()

    report = tr.transfer(staging, prod, ME)

    assert report.dropped == {"trivia_quizzes": 1}
    with Session(prod) as s:
        assert [q.correct for q in s.scalars(select(TriviaQuiz))] == [7]
