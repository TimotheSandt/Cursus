"""Actions de l'administrateur : comptes, cours partagés, signalements, inscriptions, journal."""

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.admin.schemas import (
    AccountOut,
    ActionOut,
    CourseReportOut,
    LoginProviderOut,
    QuestionReportOut,
    ReportsOut,
    SharedCourseOut,
)
from app.ai import pool
from app.ai.registry import AIContext
from app.auth import crypto, external
from app.auth.service import create_reset
from app.claude_app import oauth
from app.config import Settings
from app.courses.copies import PENDING
from app.culture import twins
from app.models import (
    AdminAction,
    AIConnection,
    AIShare,
    AuthSession,
    Course,
    CourseAuthor,
    CourseOffer,
    CourseReader,
    CourseReport,
    Friendship,
    InstanceSettings,
    LoginIdentity,
    LoginProvider,
    QuizRoom,
    QuizRoomInvite,
    TriviaQuestion,
    TriviaReport,
    TriviaTwin,
    User,
)

LOG_LENGTH = 100


def label(user: User) -> str:
    return user.username or user.email


def _log_name(user: User) -> str:
    """Nom écrit dans le journal, qui survit au compte : jamais l'e-mail."""
    return user.username or f"n° {user.id}"


def log(session: Session, text: str) -> None:
    session.add(AdminAction(text=text))


# --- Comptes ----------------------------------------------------------------------------------


def accounts(session: Session) -> list[AccountOut]:
    given = or_(
        Course.visibility == "public",
        Course.share_token.is_not(None),
        Course.id.in_(select(CourseReader.course_id)),
        Course.id.in_(select(CourseOffer.course_id)),
    )

    def count(*where: object) -> dict[int, int]:
        stmt = select(Course.user_id, func.count()).group_by(Course.user_id)
        return {u: n for u, n in session.execute(stmt.where(*where)) if u}  # type: ignore[arg-type]

    total, shared, public = count(), count(given), count(Course.visibility == "public")
    followers = {
        u: n
        for u, n in session.execute(
            select(Course.user_id, func.count(CourseReader.user_id.distinct()))
            .join(CourseReader, CourseReader.course_id == Course.id)
            .group_by(Course.user_id)
        )
        if u
    }
    return [
        AccountOut(
            id=u.id,
            email=u.email,
            username=u.username,
            is_admin=u.is_admin,
            sharing_blocked=u.sharing_blocked,
            suspended=u.suspended,
            quiz_editor=u.quiz_editor,
            created_at=u.created_at,
            last_seen_at=u.last_seen_at,
            courses=total.get(u.id, 0),
            shared=shared.get(u.id, 0),
            followers=followers.get(u.id, 0),
            public=public.get(u.id, 0),
        )
        for u in session.scalars(select(User).order_by(User.is_admin.desc(), User.created_at))
    ]


def _take_down(session: Session, course_ids: Sequence[int]) -> None:
    """Sort des cours du catalogue et coupe leurs liens (accès donnés à un compte précis gardés).
    Un lecteur qui perd l'accès garde sa progression : il la retrouve si le cours revient."""
    session.execute(
        update(Course)
        .where(Course.id.in_(course_ids))
        .values(visibility="private", published_at=None, share_token=None)
    )
    session.execute(
        delete(CourseReader).where(
            CourseReader.course_id.in_(course_ids), CourseReader.via.in_(("public", "link"))
        )
    )
    session.execute(
        delete(CourseOffer).where(
            CourseOffer.course_id.in_(course_ids), CourseOffer.status == PENDING
        )
    )
    session.execute(delete(CourseReport).where(CourseReport.course_id.in_(course_ids)))


def set_sharing_blocked(session: Session, user: User, blocked: bool) -> None:
    if user.sharing_blocked == blocked:
        return
    user.sharing_blocked = blocked
    if blocked:
        _take_down(session, session.scalars(select(Course.id).filter_by(user_id=user.id)).all())
        session.execute(delete(QuizRoomInvite).where(QuizRoomInvite.from_user_id == user.id))
        # Invitations à écrire ses cours : les co-auteurs qui ont accepté restent.
        own = select(Course.id).where(Course.user_id == user.id)
        session.execute(
            delete(CourseAuthor).where(
                CourseAuthor.course_id.in_(own), CourseAuthor.accepted_at.is_(None)
            )
        )
        # Demandes d'ami sans réponse : les amis déjà acceptés restent.
        session.execute(
            delete(Friendship).where(
                Friendship.requester_id == user.id, Friendship.status == "pending"
            )
        )
        # IA prêtées : les invitations sans réponse tombent, les prêts acceptés restent.
        mine = select(AIConnection.id).where(AIConnection.user_id == user.id)
        session.execute(
            delete(AIShare).where(AIShare.connection_id.in_(mine), AIShare.accepted_at.is_(None))
        )
    log(session, f"Partage {'bloqué' if blocked else 'débloqué'} pour le compte {_log_name(user)}")
    session.commit()


def set_suspended(session: Session, user: User, suspended: bool) -> None:
    if user.suspended == suspended:
        return
    user.suspended = suspended
    if suspended:
        session.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    log(session, f"Compte {_log_name(user)} {'suspendu' if suspended else 'réactivé'}")
    session.commit()
    if suspended:
        oauth.disconnect(session, user.id)


def set_quiz_editor(session: Session, user: User, editor: bool) -> None:
    """Donne ou retire le rôle de rédacteur de quiz (ADM-10) ; ses questions restent."""
    if user.quiz_editor == editor:
        return
    user.quiz_editor = editor
    done = "donné au" if editor else "retiré au"
    log(session, f"Rôle de rédacteur de quiz {done} compte {_log_name(user)}")
    session.commit()


def new_password_link(session: Session, user: User) -> str:
    token = create_reset(session, user)
    log(session, f"Lien de nouveau mot de passe créé pour le compte {_log_name(user)}")
    session.commit()
    return token


def delete_account(session: Session, admin: User, user: User, keep_public: bool) -> None:
    """Supprime le compte et tout ce qui lui appartient (CASCADE). `keep_public` : ses parcours
    du catalogue passent d'abord à l'administrateur, et leurs lecteurs les gardent."""
    kept: Sequence[int] = []
    if keep_public:
        kept = session.scalars(
            select(Course.id).where(Course.user_id == user.id, Course.visibility == "public")
        ).all()
        # Ses choix d'IA désignent ses propres connexions, supprimées avec lui.
        session.execute(
            update(Course).where(Course.id.in_(kept)).values(user_id=admin.id, ai_options=None)
        )
        # Auteur désormais : il n'en est plus lecteur, et n'a plus à répondre à une offre.
        for link in (CourseReader, CourseOffer, CourseReport, CourseAuthor):
            session.execute(delete(link).where(link.course_id.in_(kept), link.user_id == admin.id))
    # Accords d'IA de ses contenus à plusieurs : sans clé étrangère, ils ne tombent pas seuls.
    rooms = session.scalars(select(QuizRoom.id).where(QuizRoom.host_id == user.id))
    gone = session.scalars(
        select(Course.id).where(Course.user_id == user.id, Course.id.not_in(kept))
    )
    for context in [AIContext("room", i) for i in rooms] + [AIContext("course", i) for i in gone]:
        pool.close(session, context)
    name, user_id = _log_name(user), user.id
    session.execute(delete(User).where(User.id == user_id))
    end = f", {len(kept)} parcours du catalogue gardé{'s' if len(kept) > 1 else ''}" if kept else ""
    log(session, f"Compte {name} supprimé{end}")
    session.commit()
    oauth.disconnect(session, user_id)


# --- Cours partagés ---------------------------------------------------------------------------


def shared_courses(session: Session) -> list[SharedCourseOut]:
    """Cours au catalogue ou avec un lien, et ceux retirés. Un cours partagé seulement avec des
    comptes précis reste entre eux : il n'est pas listé."""
    followers = (
        select(func.count())
        .select_from(CourseReader)
        .where(CourseReader.course_id == Course.id)
        .scalar_subquery()
    )
    stmt = (
        select(Course, User, followers)
        .join(User, User.id == Course.user_id)
        .where(
            or_(
                Course.visibility == "public",
                Course.share_token.is_not(None),
                Course.removed_reason.is_not(None),
            )
        )
        .order_by(Course.removed_reason.is_not(None), Course.id.desc())
    )
    return [
        SharedCourseOut(
            id=c.id,
            title=c.title,
            author=label(u),
            public=c.visibility == "public",
            link=c.share_token is not None,
            followers=n,
            removed_reason=c.removed_reason,
        )
        for c, u, n in session.execute(stmt)
    ]


def remove_course(session: Session, course: Course, reason: str) -> None:
    course.removed_reason = reason
    _take_down(session, [course.id])
    log(session, f"« {course.title} » retiré du partage : {reason}")
    session.commit()


def allow_course(session: Session, course: Course) -> None:
    course.removed_reason = None
    log(session, f"« {course.title} » peut de nouveau être partagé")
    session.commit()


# --- Signalements -----------------------------------------------------------------------------


def reports(session: Session) -> ReportsOut:
    courses: dict[int, CourseReportOut] = {}
    for report, course, author in session.execute(
        select(CourseReport, Course, User)
        .join(Course, Course.id == CourseReport.course_id)
        .join(User, User.id == Course.user_id)
        .where(Course.visibility == "public")
        .order_by(CourseReport.created_at)
    ):
        entry = courses.setdefault(
            course.id,
            CourseReportOut(
                course_id=course.id, title=course.title, author=label(author), reasons=[]
            ),
        )
        entry.reasons.append(report.reason)

    by_question: defaultdict[int, list[TriviaReport]] = defaultdict(list)
    decided: set[int] = set()
    for item, by_admin in session.execute(
        select(TriviaReport, User.is_admin)
        .join(User, User.id == TriviaReport.user_id)
        .order_by(TriviaReport.created_at)
    ):
        by_question[item.question_id].append(item)
        if by_admin:  # signalée par l'administrateur : déjà retirée par lui
            decided.add(item.question_id)
    waiting = [i for i in by_question if i not in decided]
    questions = session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(waiting)))
    found = {q.id: q for q in questions}
    return ReportsOut(
        courses=list(courses.values()),
        questions=[
            QuestionReportOut(
                question_id=i,
                question=found[i].question,
                answer=found[i].choices[found[i].correct_index],
                explanation=found[i].explanation,
                reasons=[r.reason for r in by_question[i] if r.reason],
                reports=len(by_question[i]),
                hidden=found[i].status != "active",
            )
            for i in waiting
        ],
    )


def dismiss_course(session: Session, course: Course) -> None:
    session.execute(delete(CourseReport).where(CourseReport.course_id == course.id))
    log(session, f"Signalement traité, « {course.title} » gardé au catalogue")
    session.commit()


def settle_question(session: Session, question: TriviaQuestion, keep: bool) -> None:
    if keep and question.status == twins.SET_ASIDE:
        question.compared = True  # déjà jugée : « Chercher les doubles » n'y revient pas
        session.execute(
            update(TriviaTwin)
            .where(TriviaTwin.question_id == question.id, TriviaTwin.status == "retired")
            .values(status="linked")
        )
    question.status = "active" if keep else "hidden"
    session.execute(delete(TriviaReport).where(TriviaReport.question_id == question.id))
    log(session, f"Question « {question.question} » {'gardée' if keep else 'retirée'}")
    session.commit()


def set_doubles_auto(session: Session, level: int | None) -> None:
    _site_row(session).doubles_auto = twins.NEVER_AUTO if level is None else level
    said = {None: "jamais", 0: "toujours"}.get(level, f"à partir de {level} % de confiance")
    log(session, f"Questions en double traitées d'office : {said}")
    session.commit()


# --- Site -------------------------------------------------------------------------------------


def actions(session: Session) -> list[ActionOut]:
    stmt = select(AdminAction).order_by(AdminAction.id.desc()).limit(LOG_LENGTH)
    return [ActionOut(text=a.text, created_at=a.created_at) for a in session.scalars(stmt)]


def login_providers(session: Session, settings: Settings) -> list[LoginProviderOut]:
    """Services de connexion possibles (ACC-10) ; le secret n'est jamais renvoyé."""
    saved = {row.kind: row.client_id for row in session.scalars(select(LoginProvider))}
    ready = external.available(session, settings)
    used = select(LoginIdentity.kind, func.count()).group_by(LoginIdentity.kind)
    accounts = {kind: count for kind, count in session.execute(used)}
    return [
        LoginProviderOut(
            kind=kind,
            label=info.label,
            client_id=saved.get(kind),
            ready=kind in ready,
            callback_url=external.callback_url(settings, kind),
            console_url=info.console_url,
            accounts=accounts.get(kind, 0),
        )
        for kind, info in external.SERVICES.items()
    ]


def save_login_provider(
    session: Session, settings: Settings, kind: external.Kind, client_id: str, secret: str
) -> None:
    """Enregistre l'accès. Lève KeyStoreError sans SECRET_KEY."""
    row = session.get(LoginProvider, kind)
    if row is None:
        row = LoginProvider(kind=kind)
        session.add(row)
    row.client_id = client_id
    row.secret = crypto.encrypt(settings.secret_key, secret)
    log(session, f"Connexion avec {external.SERVICES[kind].label} configurée")
    session.commit()


def remove_login_provider(session: Session, kind: external.Kind) -> None:
    """Les comptes gardent leur lien : il resservira si le service est configuré de nouveau."""
    session.execute(delete(LoginProvider).where(LoginProvider.kind == kind))
    log(session, f"Connexion avec {external.SERVICES[kind].label} retirée")
    session.commit()


def _site_row(session: Session) -> InstanceSettings:
    row = session.get(InstanceSettings, 1)
    if row is None:
        row = InstanceSettings(id=1)
        session.add(row)
    return row


def set_registration(session: Session, is_open: bool) -> None:
    _site_row(session).registration_open = is_open
    log(session, f"Inscriptions {'ouvertes' if is_open else 'fermées'}")
    session.commit()


def set_weak_passwords(session: Session, allowed: bool) -> None:
    """Vaut pour les prochains mots de passe choisis ; ceux qui existent ne changent pas."""
    _site_row(session).allow_weak_passwords = allowed
    log(session, f"Mots de passe faibles {'autorisés' if allowed else 'refusés'}")
    session.commit()
