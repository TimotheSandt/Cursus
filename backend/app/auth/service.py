"""Comptes et sessions."""

import re
import unicodedata
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import passwords
from app.auth.security import hash_password, new_token, token_hash, verify_password
from app.claude_app import oauth
from app.config import Settings
from app.models import (
    AuthSession,
    Course,
    Document,
    InstanceSettings,
    LoginIdentity,
    PasswordReset,
    User,
)

SHARING_BLOCKED = "L'administrateur a bloqué le partage pour ton compte."
SEEN_EVERY = timedelta(minutes=10)
RESET_LIFETIME = timedelta(hours=24)


class EmailTaken(Exception):
    pass


class UsernameTaken(Exception):
    pass


class BadUsername(Exception):
    """Pseudo refusé ; le message dit pourquoi."""


# Lettres latines (accents compris), chiffres, « _ », « - » et « . », en commençant par une
# lettre ou un chiffre : pas d'espace, d'arobase ni de caractère invisible.
_USERNAME = re.compile(r"[A-Za-z0-9À-ÖØ-öø-ÿ][A-Za-z0-9À-ÖØ-öø-ÿ_.-]{2,19}")


def username_key(username: str) -> str:
    """Forme comparée : « Timothé » et « timothe » sont le même pseudo."""
    plain = unicodedata.normalize("NFKD", username.strip().lower())
    return "".join(c for c in plain if not unicodedata.combining(c))


def _free_username(session: Session, username: str, user_id: int | None) -> tuple[str, str]:
    """Pseudo valide et libre, avec sa forme comparée. Lève BadUsername ou UsernameTaken."""
    clean = unicodedata.normalize("NFC", username.strip())
    if not _USERNAME.fullmatch(clean):
        raise BadUsername(
            "Un pseudo fait 3 à 20 caractères : lettres, chiffres, « _ », « - » ou « . », "
            "sans espace."
        )
    key = username_key(clean)
    owner = session.scalar(select(User.id).where(User.username_key == key))
    if owner is not None and owner != user_id:
        raise UsernameTaken(clean)
    return clean, key


def set_username(session: Session, user: User, username: str) -> None:
    """Choisit (ou change) le pseudo. Lève BadUsername ou UsernameTaken."""
    user.username, user.username_key = _free_username(session, username, user.id)
    try:
        session.commit()
    except IntegrityError as exc:  # pris au même moment par un autre compte
        session.rollback()
        raise UsernameTaken(username) from exc


def search_username(session: Session, query: str, exclude_id: int, limit: int = 8) -> list[User]:
    """Comptes dont le pseudo commence par `query` (2 caractères au moins)."""
    key = username_key(query)
    if len(key) < 2:
        return []
    return list(
        session.scalars(
            select(User)
            .where(
                User.username_key.startswith(key, autoescape=True),
                User.id != exclude_id,
                User.suspended.is_(False),
            )
            .order_by(User.username_key)
            .limit(limit)
        )
    )


def normalize_email(email: str) -> str:
    return email.strip().lower()


def registration_open(session: Session, settings: Settings) -> bool:
    """Réglage de l'espace admin, sinon celui du serveur (ALLOW_REGISTRATION)."""
    row = session.get(InstanceSettings, 1)
    if row is None or row.registration_open is None:
        return settings.allow_registration
    return row.registration_open


def weak_passwords_allowed(session: Session) -> bool:
    """Réglage de l'espace admin."""
    row = session.get(InstanceSettings, 1)
    return row is not None and row.allow_weak_passwords


def check_password(session: Session, password: str, *personal: str | None) -> None:
    """Règles du site pour un nouveau mot de passe. Lève WeakPassword."""
    passwords.check(password, weak_passwords_allowed(session), *personal)


def register(
    session: Session, settings: Settings, email: str, password: str, username: str | None = None
) -> User:
    """Crée un compte. La force du mot de passe se vérifie avant (check_password). Lève
    EmailTaken, BadUsername ou UsernameTaken."""
    user = create_account(session, settings, email, password, username)
    session.commit()
    return user


def create_account(
    session: Session, settings: Settings, email: str, password: str | None, username: str | None
) -> User:
    """Comme `register`, sans valider la transaction. Sans mot de passe : créé avec un service."""
    email = normalize_email(email)
    if session.scalar(select(User).where(User.email == email)):
        raise EmailTaken(email)
    name, key = _free_username(session, username, None) if username is not None else (None, None)
    if settings.admin_email:
        is_admin = email == normalize_email(settings.admin_email)
    else:
        is_admin = not session.scalar(select(func.count()).select_from(User))
    user = User(
        email=email,
        password_hash=hash_password(password) if password is not None else None,
        is_admin=is_admin,
        username=name,
        username_key=key,
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError as exc:  # e-mail ou pseudo pris au même moment par un autre compte
        session.rollback()
        if "username_key" in str(exc.orig):
            raise UsernameTaken(username) from exc
        raise EmailTaken(email) from exc
    if is_admin:
        # Cours et documents créés avant les comptes : ils reviennent à l'administrateur.
        for model in (Course, Document):
            session.execute(update(model).where(model.user_id.is_(None)).values(user_id=user.id))
    return user


def authenticate(session: Session, email: str, password: str) -> User | None:
    user = session.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None or user.password_hash is None:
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
    if auth.user.suspended:
        return None
    return auth.user


def touch(session: Session, user: User) -> None:
    """Note la visite du compte, au plus une fois toutes les SEEN_EVERY."""
    now = datetime.now(UTC)
    seen = user.last_seen_at
    if seen is not None and seen.tzinfo is None:  # SQLite ne garde pas le fuseau
        seen = seen.replace(tzinfo=UTC)
    if seen is None or now - seen > SEEN_EVERY:
        user.last_seen_at = now
        session.commit()


def create_reset(session: Session, user: User) -> str:
    """Jeton de nouveau mot de passe, qui remplace le précédent (sans valider la transaction)."""
    token = new_token()
    session.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    session.add(
        PasswordReset(
            token_hash=token_hash(token),
            user_id=user.id,
            expires_at=datetime.now(UTC) + RESET_LIFETIME,
        )
    )
    return token


def reset_password(session: Session, token: str, password: str) -> bool:
    """Change le mot de passe avec un jeton (une seule fois) et ferme les sessions ouvertes,
    app Claude comprise. Les services reliés (Google…) sont retirés aussi : on refait le mot
    de passe quand quelqu'un d'autre a pu entrer, et il a pu relier le sien. Lève WeakPassword,
    et le lien reste alors utilisable."""
    user_id = session.scalar(
        delete(PasswordReset)
        .where(
            PasswordReset.token_hash == token_hash(token),
            PasswordReset.expires_at > datetime.now(UTC),
        )
        .returning(PasswordReset.user_id)
    )
    if user_id is None:
        return False
    user = session.get_one(User, user_id)
    try:
        check_password(session, password, user.email, user.username)
    except passwords.WeakPassword:
        session.rollback()
        raise
    user.password_hash = hash_password(password)
    session.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
    session.execute(delete(LoginIdentity).where(LoginIdentity.user_id == user_id))
    session.commit()
    oauth.disconnect(session, user_id)
    return True


def change_password(session: Session, user: User, password: str, token: str | None) -> None:
    """Change le mot de passe et ferme les autres sessions (`token` : celle qui reste), app
    Claude comprise. L'appelant a vérifié l'ancien mot de passe. Lève WeakPassword."""
    check_password(session, password, user.email, user.username)
    user.password_hash = hash_password(password)
    others = delete(AuthSession).where(AuthSession.user_id == user.id)
    if token:
        others = others.where(AuthSession.token_hash != token_hash(token))
    session.execute(others)
    session.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    session.commit()
    oauth.disconnect(session, user.id)


def close_session(session: Session, token: str) -> None:
    session.execute(delete(AuthSession).where(AuthSession.token_hash == token_hash(token)))
    session.commit()


_DUMMY_HASH = hash_password("mot de passe factice")
