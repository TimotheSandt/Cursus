"""Comptes et sessions."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.auth.security import hash_password, new_token, token_hash, verify_password
from app.config import Settings
from app.models import AuthSession, Course, Document, User


class EmailTaken(Exception):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def register(session: Session, settings: Settings, email: str, password: str) -> User:
    email = normalize_email(email)
    if session.scalar(select(User).where(User.email == email)):
        raise EmailTaken(email)
    if settings.admin_email:
        is_admin = email == normalize_email(settings.admin_email)
    else:
        is_admin = not session.scalar(select(func.count()).select_from(User))
    user = User(email=email, password_hash=hash_password(password), is_admin=is_admin)
    session.add(user)
    session.flush()
    if is_admin:
        # Cours et documents créés avant les comptes : ils reviennent à l'administrateur.
        for model in (Course, Document):
            session.execute(update(model).where(model.user_id.is_(None)).values(user_id=user.id))
    session.commit()
    return user


def authenticate(session: Session, email: str, password: str) -> User | None:
    user = session.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        # Même coût qu'un vrai essai, pour ne pas révéler quels comptes existent.
        verify_password(password, _DUMMY_HASH)
        return None
    return user if verify_password(password, user.password_hash) else None


def open_session(session: Session, settings: Settings, user: User) -> str:
    token = new_token()
    now = datetime.now(UTC)
    session.add(
        AuthSession(
            token_hash=token_hash(token),
            user_id=user.id,
            expires_at=now + timedelta(days=settings.session_days),
        )
    )
    session.execute(delete(AuthSession).where(AuthSession.expires_at < now))
    session.commit()
    return token


def user_for_token(session: Session, token: str) -> User | None:
    auth = session.get(AuthSession, token_hash(token))
    if auth is None:
        return None
    expires = auth.expires_at
    if expires.tzinfo is None:  # SQLite ne garde pas le fuseau
        expires = expires.replace(tzinfo=UTC)
    if expires < datetime.now(UTC):
        session.delete(auth)
        session.commit()
        return None
    return auth.user


def close_session(session: Session, token: str) -> None:
    session.execute(delete(AuthSession).where(AuthSession.token_hash == token_hash(token)))
    session.commit()


_DUMMY_HASH = hash_password("mot de passe factice")
