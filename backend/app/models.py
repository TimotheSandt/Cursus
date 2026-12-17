"""Tables de la base."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class User(Base):
    """Compte d'un élève. Chaque compte ne voit que ses propres cours et documents."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    # L'administrateur (propriétaire du serveur) peut seul utiliser un abonnement Claude.
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuthSession(Base):
    """Session de connexion. Seule l'empreinte SHA-256 du jeton est stockée."""

    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class UserSettings(Base):
    """Options d'IA d'un compte (les IA choisies par rôle sont dans ai_roles)."""

    __tablename__ = "user_settings"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # L'IA économique écrit les leçons et tests des modules jusqu'à ce niveau (compris).
    light_max_level: Mapped[str] = mapped_column(
        String(20), default="debutant", server_default="debutant"
    )
    # L'IA de revue relit chaque leçon dès qu'elle est écrite (sinon : à la demande).
    review_auto: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class AIConnection(Base):
    """Fournisseur d'IA configuré par un compte : modèle, adresse éventuelle et secret
    (clé API ou token) chiffré (voir app/auth/crypto.py). Un compte peut avoir plusieurs
    connexions du même type (deux clés, deux tunnels…) ; `model` est le modèle par défaut, un
    rôle (ai_roles) peut en choisir un autre avec la même clé."""

    __tablename__ = "ai_connections"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    # Nom choisi par l'utilisateur pour reconnaître la connexion (« Gemini perso »).
    label: Mapped[str] = mapped_column(String(100), default="", server_default="")
    model: Mapped[str] = mapped_column(String(200))
    base_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AIRole(Base):
    """IA choisie par un compte pour un rôle : « main » (plan, leçons, tuteur…), « light »
    (leçons simples, facultative), « review » (relecture, facultative)."""

    __tablename__ = "ai_roles"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(10), primary_key=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("ai_connections.id", ondelete="CASCADE"), index=True
    )
    # Modèle à utiliser avec cette connexion ; None : le modèle par défaut de la connexion.
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)


course_documents = Table(
    "course_documents",
    Base.metadata,
    Column("course_id", ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("document_id", ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True),
)


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Vide seulement pour les cours créés avant les comptes (rattachés au premier admin).
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    topic: Mapped[str] = mapped_column(String(300))
    # Plage de niveaux : de `level` à `level_end` (None pour les anciens cours : même niveau).
    level: Mapped[str] = mapped_column(String(20))
    level_end: Mapped[str | None] = mapped_column(String(20), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # « planning » : plan en cours de génération (en arrière-plan) ; « ready » ; « failed ».
    status: Mapped[str] = mapped_column(String(20), default="ready", server_default="ready")
    # Dernière erreur de génération (plan ou génération complète), vidée à la relance.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Génération complète demandée : toutes les leçons et tous les tests.
    full_generation: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # « private » ou « public » (catalogue). Public : seulement un cours complet, vérifié.
    visibility: Mapped[str] = mapped_column(String(10), default="private", server_default="private")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Lien de partage (jeton aléatoire), None si désactivé.
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)

    documents: Mapped[list["Document"]] = relationship(secondary=course_documents)
    modules: Mapped[list["Module"]] = relationship(
        back_populates="course",
        order_by="Module.position",
        cascade="all, delete-orphan",
    )


class Module(Base):
    __tablename__ = "modules"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    objectives: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Niveau visé par le module, dans la plage du cours (None pour les anciens cours).
    level: Mapped[str | None] = mapped_column(String(20), nullable=True)

    course: Mapped[Course] = relationship(back_populates="modules")
    lessons: Mapped[list["Lesson"]] = relationship(
        back_populates="module",
        order_by="Lesson.position",
        cascade="all, delete-orphan",
    )


class Lesson(Base):
    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(primary_key=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    # « lesson », « test » (fin de module) ou « exam » (examen final du cours).
    kind: Mapped[str] = mapped_column(String(10), default="lesson", server_default="lesson")
    title: Mapped[str] = mapped_column(String(300))
    summary: Mapped[str] = mapped_column(Text)
    # Dernière erreur de génération de cette leçon, vidée à la relance.
    generation_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Liste de blocs (voir app/courses/blocks.py), None tant que la leçon n'est pas générée.
    blocks: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Extraits de documents utilisés pour écrire la leçon :
    # [{document_id, filename, page, excerpt}].
    sources: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    # IA qui a écrit la leçon (« Gemini · gemini-3.5-flash »).
    generated_by: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # Relecture par l'IA de revue (voir app/courses/review.py), vidée quand la leçon change.
    review: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(300), nullable=True)
    review_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    module: Mapped[Module] = relationship(back_populates="lessons")


class CourseReader(Base):
    """Compte qui suit le cours d'un autre : partagé avec lui, par lien, ou public."""

    __tablename__ = "course_readers"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # « account » (ajouté par l'auteur), « link » (lien de partage) ou « public » (catalogue).
    via: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LessonProgress(Base):
    """Progression d'un compte sur une leçon (chaque lecteur a la sienne)."""

    __tablename__ = "lesson_progress"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    score_correct: Mapped[int] = mapped_column(Integer)
    score_total: Mapped[int] = mapped_column(Integer)


class Document(Base):
    """Document importé (PDF, DOCX, texte). On garde le texte découpé, pas le fichier."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    filename: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(10))
    size: Mapped[int] = mapped_column(Integer)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="document",
        order_by="Chunk.position",
        cascade="all, delete-orphan",
    )


class Chunk(Base):
    """Passage d'un document, unité de recherche et de citation."""

    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text)

    document: Mapped[Document] = relationship(back_populates="chunks")
