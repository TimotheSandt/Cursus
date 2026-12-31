"""Tables de la base."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Table,
    Text,
    UniqueConstraint,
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
    # None : compte créé avec un service (Google…), qui n'a pas choisi de mot de passe.
    password_hash: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Pseudo montré aux autres comptes ; vide pour un compte d'avant qu'il soit obligatoire ou
    # tout juste créé avec un service, à qui l'app le demande avant tout (ACC-07).
    username: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Pseudo sans majuscules ni accents : unique, sert à retrouver quelqu'un.
    username_key: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    # Accepte d'apparaître dans le classement de tout le site (AMI-06) : non par défaut.
    public_ranking: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # L'administrateur (propriétaire du serveur) peut seul utiliser un abonnement Claude.
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    # Décidés par l'administrateur (ADM-01) : ne plus partager ni inviter ; ne plus se connecter.
    sharing_blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    suspended: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Rédacteur de quiz (ADM-10) : prépare le défi du lendemain et écrit des questions.
    quiz_editor: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Dernière visite, à quelques minutes près (voir auth.service.touch).
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuthSession(Base):
    """Session de connexion. Seule l'empreinte SHA-256 du jeton est stockée."""

    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class LoginProvider(Base):
    """Service de connexion (Google, GitHub, Discord) configuré par l'administrateur (ACC-10)."""

    __tablename__ = "login_providers"

    kind: Mapped[str] = mapped_column(String(20), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(300))
    # Chiffré avec SECRET_KEY (app/auth/crypto.py), jamais renvoyé.
    secret: Mapped[str] = mapped_column(Text)


class LoginIdentity(Base):
    """Compte d'un service extérieur relié à un compte Cursus : il suffit pour s'y connecter."""

    __tablename__ = "login_identities"
    __table_args__ = (
        UniqueConstraint("kind", "subject"),
        UniqueConstraint("user_id", "kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))
    # Identifiant du compte chez le service : lui seul le désigne, l'e-mail peut changer.
    subject: Mapped[str] = mapped_column(String(255))
    # E-mail chez le service, montré dans Réglages.
    email: Mapped[str] = mapped_column(String(320))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ClaudeGrant(Base):
    """Accès d'une app d'IA (Claude, Codex, Gemini…) aux cours d'un compte, par
    le connecteur (voir app/claude_app). Seules les empreintes SHA-256 des jetons sont gardées."""

    __tablename__ = "claude_grants"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # « App Claude », « Codex », adresse d'un site…, montré dans Réglages.
    client: Mapped[str] = mapped_column(String(80))
    access_hash: Mapped[str] = mapped_column(String(64), unique=True)
    access_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    refresh_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Jeton de renouvellement d'avant, encore accepté un court moment (réponse perdue en route).
    previous_refresh_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    refreshed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PasswordReset(Base):
    """Lien de nouveau mot de passe créé par l'administrateur (empreinte du jeton seulement)."""

    __tablename__ = "password_resets"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InstanceSettings(Base):
    """Réglages du site faits dans l'espace admin (une seule ligne, id 1)."""

    __tablename__ = "instance_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    # None : jamais réglé ici, ALLOW_REGISTRATION (.env) décide.
    registration_open: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Accepte les mots de passe courts ou faciles à deviner (ACC-08) : non par défaut.
    allow_weak_passwords: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    # Confiance (0 à 100) à partir de laquelle « Chercher les doubles » agit sans demander
    # (CUL-31) : 0 toujours, 101 jamais (aucune confiance n'y arrive).
    doubles_auto: Mapped[int] = mapped_column(Integer, default=90, server_default="90")


class AdminAction(Base):
    """Journal des actions d'administration."""

    __tablename__ = "admin_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CourseReport(Base):
    """Signalement d'un cours du catalogue par un lecteur ; effacé une fois traité."""

    __tablename__ = "course_reports"
    __table_args__ = (UniqueConstraint("user_id", "course_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class UserSettings(Base):
    """Options d'IA d'un compte (les IA choisies par rôle sont dans ai_roles)."""

    __tablename__ = "user_settings"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # L'IA économique écrit les leçons et tests des niveaux de `light_min_level` à
    # `light_max_level` (compris).
    light_min_level: Mapped[str] = mapped_column(
        String(20), default="debutant", server_default="debutant"
    )
    light_max_level: Mapped[str] = mapped_column(
        String(20), default="debutant", server_default="debutant"
    )
    # L'IA principale peut confier à l'IA économique des modules simples hors de la plage
    # (jamais au niveau expert).
    light_auto: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # L'IA de revue relit le contenu dès qu'il est écrit (sinon : à la demande).
    review_auto: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Tours « relecture → réécriture par l'IA qui a écrit la leçon » (0 : relecture seule).
    review_iterations: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Sessions GPU (administrateur) : GPU d'OVH autorisés (None : liste par défaut).
    gpu_flavors: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    # Instances demandées par l'IA : lancées sans demander si l'estimation reste sous
    # `cloud_auto_max_eur` (et sous le plafond du mois).
    cloud_auto_approve: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    cloud_auto_max_eur: Mapped[float] = mapped_column(Float, default=1.0, server_default="1.0")
    # Préparations approfondies d'exercices (atelier) lancées sans demander : non par défaut.
    workshop_auto: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # L'IA du compte écrit de temps en temps des questions de Culture G pour tous (CUL-22).
    culture_contribute: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Ce que la revue lit d'un coup : lecon, section, niveau (défaut) ou cours ; elle part
    # quand tout ce contenu est écrit.
    review_scope: Mapped[str] = mapped_column(String(10), default="niveau", server_default="niveau")
    # Ce qu'une demande d'écriture génère : lecon (défaut), section ou niveau.
    generation_unit: Mapped[str] = mapped_column(
        String(10), default="lecon", server_default="lecon"
    )
    # IA de secours (ai_fallbacks) : essayées quand l'IA d'un rôle échoue.
    fallback_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Si aucune IA plus bas dans la liste ne répond, essayer aussi celles placées plus haut.
    fallback_up: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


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
    # Réglages propres au type (session GPU : {"flavor": "auto" | nom OVH, "hours": n}).
    options: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AIShare(Base):
    """Connexion d'IA partagée avec un autre compte (AIP-19), avec une limite par mois. Le
    propriétaire est celui de la connexion ; ce qui est dépensé se lit dans ai_usage."""

    __tablename__ = "ai_shares"
    __table_args__ = (UniqueConstraint("connection_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    connection_id: Mapped[int] = mapped_column(ForeignKey("ai_connections.id", ondelete="CASCADE"))
    # Compte invité.
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Dollars par mois civil (UTC).
    limit_usd: Mapped[float] = mapped_column(Float)
    # Modèles permis (ai/model_rule.py) : « all », « only » (seulement `models`) ou « except ».
    models_mode: Mapped[str] = mapped_column(String(10), default="all", server_default="all")
    models: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    paused: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Vide tant que l'invité n'a pas accepté.
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AIGrant(Base):
    """Accord d'un compte pour prêter ses IA à un contenu écrit à plusieurs (salon, cours),
    retirable à tout moment (ai/pool.py)."""

    __tablename__ = "ai_grants"
    __table_args__ = (UniqueConstraint("context_kind", "context_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # « room » ou « course », sans clé étrangère : pool.close efface les accords d'un contenu.
    context_kind: Mapped[str] = mapped_column(String(10))
    context_id: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Dollars pour tout ce contenu ; None : sans limite.
    limit_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AITurn(Base):
    """Tour d'un contributeur dans un contenu écrit à plusieurs (une leçon, un lot de
    questions). Créé à la réservation, effacé si l'écriture échoue."""

    __tablename__ = "ai_turns"
    __table_args__ = (Index("ix_ai_turns_context", "context_kind", "context_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    context_kind: Mapped[str] = mapped_column(String(10))
    context_id: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AIRole(Base):
    """IA choisie par un compte pour un rôle : « main » (plan, leçons, tuteur…), « light »
    (leçons simples, facultative), « review » (relecture, facultative) ; et IA par défaut
    des assistants (roles.USES : « assistant », « coach »)."""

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


class AIFallback(Base):
    """Liste classée des IA de secours d'un compte (connexion + modèle), de la plus forte
    (position 0) à la plus faible. Sans ligne : le modèle par défaut de chaque connexion,
    dans l'ordre des connexions (voir app/ai/fallback.py)."""

    __tablename__ = "ai_fallbacks"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("ai_connections.id", ondelete="CASCADE"), index=True
    )
    model: Mapped[str] = mapped_column(String(200))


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
    # « planning » : plan en cours de génération (en arrière-plan) ; « ready » ; « failed » ;
    # « waiting » : plan à écrire depuis l'app d'IA de l'auteur (voir app/claude_app).
    status: Mapped[str] = mapped_column(String(20), default="ready", server_default="ready")
    # Dernière erreur de génération (plan ou génération complète), vidée à la relance.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Génération complète demandée : toutes les leçons et tous les tests.
    full_generation: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Paramètres avancés d'IA choisis à la création (voir ai.options.CourseAIOptions) ; None :
    # réglages du compte.
    ai_options: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # « private » ou « public » (catalogue). Public : seulement un cours complet, vérifié.
    visibility: Mapped[str] = mapped_column(String(10), default="private", server_default="private")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Lien de partage (jeton aléatoire), None si désactivé.
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    # Retiré du partage par l'administrateur : pourquoi (montré à l'auteur, qui ne peut plus le
    # partager tant que ce n'est pas levé). None : rien à signaler.
    removed_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Cours appuyé sur des papiers scientifiques (choisis avant le plan, cités dans les leçons).
    use_papers: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Attentes de l'élève, résumées après la discussion de cadrage (facultative).
    brief: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Classement des sources par l'IA (voir app/courses/sources.py) :
    # {"items": [{key, tier, reason}], "by": IA, "at": date}. None : classement par poids.
    sources_ranking: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # Réorientation (CAD-03) : modules gardés tels quels (leçons, contenu, progression), en
    # attente de leur place dans le nouveau plan. {id du module : position du nouveau niveau,
    # ou None avant le découpage en niveaux} ; {} : l'IA n'a rien gardé. None : choix à faire
    # (ou tous replacés).
    kept_modules: Mapped[dict[str, int | None] | None] = mapped_column(JSON, nullable=True)
    # Régénération (CAD-06..08) : ce qu'on garde de l'ancien cours, et ses parties déjà faites par
    # chacun (voir courses/regenerate.py). None : jamais régénéré.
    regeneration: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # Carte du savoir : grand domaine (liste fixe, voir courses/classify.py) et discipline
    # (texte libre, choisi par l'IA au découpage ; modifiable par l'auteur). None : non classé.
    domain: Mapped[str | None] = mapped_column(String(30), nullable=True)
    discipline: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # « parcours » : de débutant à expert, découpé en niveaux ; « cours » : un seul niveau,
    # découpé en chapitres comme un cours classique, pour travailler un cours ou réviser un
    # examen, et complétable par de nouveaux chapitres. Les chapitres sont des CourseLevel ;
    # chacun a l'essentiel (rapide, qui fait avancer) puis les détails (facultatifs, jamais
    # bloquants). Pas de résumé express : l'essentiel en tient lieu. (L'ancienne forme
    # « revision » est devenue « cours ».)
    format: Mapped[str] = mapped_column(String(10), default="parcours", server_default="parcours")
    # Cours en chapitres dont l'IA choisit le niveau (d'après le sujet et les documents).
    level_auto: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Copie d'un cours partagé (cours en chapitres), acceptée par son nouveau propriétaire :
    # cours d'origine, et documents d'origine reçus au dernier partage accepté (une mise à jour
    # n'ajoute ou ne retire que l'écart avec cette liste). None : cours qui n'est pas une copie.
    copied_from_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), index=True, nullable=True
    )
    received_docs: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)

    documents: Mapped[list["Document"]] = relationship(secondary=course_documents)
    papers: Mapped[list["CoursePaper"]] = relationship(
        order_by="CoursePaper.position", cascade="all, delete-orphan"
    )
    modules: Mapped[list["Module"]] = relationship(
        back_populates="course",
        order_by="Module.position",
        cascade="all, delete-orphan",
    )
    # Niveaux (étapes) du cours, chacun complet : résumé express, modules, examen du niveau.
    levels: Mapped[list["CourseLevel"]] = relationship(
        back_populates="course",
        order_by="CourseLevel.position",
        cascade="all, delete-orphan",
    )


class CourseLevel(Base):
    """Niveau (étape) d'un cours : une partie complète, planifiée et générée à part.

    Plusieurs étapes peuvent avoir le même niveau de base (ex. deux étapes « intermédiaire »).
    """

    __tablename__ = "course_levels"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    # Niveau de base : debutant, intermediaire, avance ou expert.
    level: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    # Notions propres à ce niveau (les autres niveaux ne les reprennent pas).
    notions: Mapped[list[str]] = mapped_column(JSON, default=list)
    # « planning » : plan du niveau en cours ; « ready » ; « failed » (voir error).
    status: Mapped[str] = mapped_column(String(20), default="planning", server_default="planning")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Cours en chapitres : mini-niveau du chapitre (« bases », « coeur », « approfondi ») ou
    # « plus_loin » (partie facultative hors du cours). None : niveau d'un parcours.
    part: Mapped[str | None] = mapped_column(String(12), nullable=True)
    # Parcours qui se sépare : noms des chemins pris à chaque séparation pour arriver à ce
    # niveau (["Texte", "Agents"]). Vide : tronc commun, ou parcours sans séparation.
    path: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    # Copie d'un cours partagé : grand chapitre d'origine (un repartage n'ajoute que les
    # chapitres que la copie n'a pas encore).
    copied_from_id: Mapped[int | None] = mapped_column(
        ForeignKey("course_levels.id", ondelete="SET NULL"), nullable=True
    )

    course: Mapped[Course] = relationship(back_populates="levels")
    modules: Mapped[list["Module"]] = relationship(
        back_populates="course_level",
        order_by="Module.position",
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
    # Niveau (étape) du cours auquel appartient le module.
    level_id: Mapped[int | None] = mapped_column(
        ForeignKey("course_levels.id", ondelete="CASCADE"), index=True, nullable=True
    )
    # « module » (leçons + test), « recap » (résumé express du niveau) ou « exam ».
    kind: Mapped[str] = mapped_column(String(10), default="module", server_default="module")
    # L'IA principale a jugé le module assez simple pour l'IA économique (voir ai/roles.py).
    simple: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # « facile », « moyen » ou « difficile » (plan de l'IA) : multiplie les XP de ses étapes.
    # None (cours d'avant) : moyen.
    difficulty: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # Branche du chemin : None pour le tronc commun, sinon le nom de la spécialisation.
    branch: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Cours en chapitres : module « détails » d'un chapitre (facultatif, après l'essentiel ;
    # il ne bloque jamais la suite). False : l'essentiel, ou un module d'un autre format.
    detail: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Cours régénéré : parties de l'ancienne version dont ce module reprend presque tout le
    # contenu, selon l'IA (numéros dans Course.regeneration).
    similar_to: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    # Copie d'un cours partagé : petit chapitre d'origine.
    copied_from_id: Mapped[int | None] = mapped_column(
        ForeignKey("modules.id", ondelete="SET NULL"), nullable=True
    )

    course: Mapped[Course] = relationship(back_populates="modules")
    course_level: Mapped[CourseLevel | None] = relationship(back_populates="modules")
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
    # « lesson », « test » (fin de module), « exam » (examen du niveau) ou « recap » (résumé
    # express du niveau : fiche de rappel + petit test, qui valide le niveau s'il est réussi).
    kind: Mapped[str] = mapped_column(String(10), default="lesson", server_default="lesson")
    title: Mapped[str] = mapped_column(String(300))
    summary: Mapped[str] = mapped_column(Text)
    # Dernière erreur de génération de cette leçon, vidée à la relance.
    generation_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Liste de blocs (voir app/courses/blocks.py), None tant que la leçon n'est pas générée.
    blocks: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Dernière réécriture importante : ceux qui avaient fait la leçon avant peuvent la refaire
    # (leurs scores sont gardés).
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Extraits de documents utilisés pour écrire la leçon :
    # [{document_id, filename, page, excerpt, url}] (url : page web d'origine, si c'en est une).
    sources: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    # IA qui a écrit la leçon (« Gemini · gemini-3.5-flash »).
    generated_by: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Compte dont l'IA a écrit la leçon (cours à plusieurs auteurs : pas toujours celui qui l'a
    # ouverte). None : écrite avant les co-auteurs, ou reçue avec une copie.
    written_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Relecture par l'IA de revue (voir app/courses/review.py), vidée quand la leçon change.
    review: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Réécritures faites par l'IA qui a écrit la leçon après une relecture.
    review_rewrites: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    review_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Notions de l'étape travaillées dans cette leçon (choisies par l'IA dans le plan) ;
    # vide pour les cours d'avant le jalon « mécaniques » (rattachement par mots, voir
    # learning/mastery.py).
    notions: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    module: Mapped[Module] = relationship(back_populates="lessons")
    papers: Mapped[list["LessonPaper"]] = relationship(
        order_by="LessonPaper.position", cascade="all, delete-orphan"
    )


class CourseReader(Base):
    """Compte qui suit le cours d'un autre : partagé avec lui, par lien, ou public."""

    __tablename__ = "course_readers"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # « account » (ajouté par l'auteur), « link » (lien de partage), « public » (catalogue) ou
    # « author » (co-auteur, voir CourseAuthor).
    via: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CourseAuthor(Base):
    """Co-auteur d'un cours (COA-01), invité par son créateur (Course.user_id, qui n'a pas de
    ligne ici). Accepté, il fait écrire et modifie le cours, et y accède par une ligne
    CourseReader « author ». Son accord pour prêter son IA est à part (AIGrant)."""

    __tablename__ = "course_authors"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # Vide tant que l'invitation n'est pas acceptée.
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CourseOffer(Base):
    """Partage d'un cours en chapitres, en attente de l'accord du receveur.

    Accepté, il donne au receveur sa propre copie du cours (la première fois) ou met à jour
    les documents de sa copie (les fois suivantes). Chaque partage doit être accepté.
    """

    __tablename__ = "course_offers"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # « account » (partagé avec son compte) ou « link » (lien ouvert par le receveur).
    via: Mapped[str] = mapped_column(String(10))
    # Documents du cours d'origine au moment du partage.
    document_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    # « pending », « accepted » ou « declined ».
    status: Mapped[str] = mapped_column(String(10), default="pending", server_default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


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
    # Résumé express réussi avant qu'il ne devienne une leçon condensée (sans test) : il
    # validait le niveau, ce qui reste acquis. Toujours faux pour une nouvelle progression.
    validates_level: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class CourseUnlock(Base):
    """Cours en chapitres : le compte a levé l'ordre imposé de ce cours (il connaît déjà
    certaines parties) ; toutes les étapes lui sont ouvertes."""

    __tablename__ = "course_unlocks"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LessonView(Base):
    """Étape ouverte par un compte (affichée avec son contenu), même sans l'avoir terminée.

    Sert au résumé express : l'avoir vu ouvre l'examen du niveau même si on a sauté des
    parties (voir courses.service.lock_reason).
    """

    __tablename__ = "lesson_views"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Document(Base):
    """Document importé (PDF, DOCX, texte, page web). On garde le texte découpé, pas le fichier."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    filename: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(10))
    size: Mapped[int] = mapped_column(Integer)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Adresse de la page web d'origine (document créé depuis une URL), sinon None.
    source_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Copie reçue avec un cours partagé : document d'origine (None : importé par le compte).
    copied_from_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )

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


class Paper(Base):
    """Papier scientifique réel, tel que renvoyé par Semantic Scholar ou arXiv (cache)."""

    __tablename__ = "papers"
    __table_args__ = (UniqueConstraint("source", "external_id", name="papers_source_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20))
    external_id: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[list[str]] = mapped_column(JSON)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    abstract: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    pdf_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    doi: Mapped[str | None] = mapped_column(String(200), nullable=True)
    venue: Mapped[str | None] = mapped_column(Text, nullable=True)
    citations: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CoursePaper(Base):
    """Papier sur lequel s'appuie un cours ; numéroté [P1], [P2]… dans les leçons."""

    __tablename__ = "course_papers"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer)

    paper: Mapped[Paper] = relationship(lazy="joined")


class LessonPaper(Base):
    """Lecture proposée à la fin d'une leçon (« Pour aller plus loin »), avec la raison."""

    __tablename__ = "lesson_papers"

    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True
    )
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text)
    # Cité dans le texte de la leçon (cours appuyé sur des papiers) ou simple lecture proposée.
    cited: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    paper: Mapped[Paper] = relationship(lazy="joined")


# --- Profil d'apprenant : suggestions, mémoire, adaptations, assistant -----------------------


class Suggestion(Base):
    """Remarque d'un compte : sur le contenu (erreur, oubli) ou sur la pédagogie (façon
    d'enseigner, d'apprendre). Relue par l'IA, qui l'accepte ou non ; l'historique des
    verdicts donne la confiance accordée à ce compte, par domaine (voir app/profile)."""

    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lesson_id: Mapped[int | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # « content » (sur le contenu) ou « pedagogy » (sur la façon d'enseigner).
    kind: Mapped[str] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(Text)
    # Domaine choisi par l'IA à la relecture (« électricité », « probabilités »…).
    domain: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    # « pending », « accepted », « partial », « rejected » ou « failed » (relecture ratée).
    status: Mapped[str] = mapped_column(String(10), default="pending")
    # Explication du verdict, adressée à l'auteur de la suggestion (ou erreur de relecture).
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Mise à jour de la leçon d'après la suggestion acceptée (profile/apply.py) : « running »,
    # « applied », « unchanged » (rien à changer) ou « failed » ; vide si pas demandée.
    apply_status: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # Ce qui a changé dans la leçon, ou l'erreur.
    apply_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class MemoryNote(Base):
    """Ce que l'IA garde en mémoire pour les prochains cours.

    `user_id` vide : mémoire globale (bonnes pratiques pédagogiques, corrections de contenu
    venues de comptes fiables), utilisée pour tout le monde. Sinon : mémoire d'un compte
    (comment il aime apprendre, ce qu'il sait, ce qui lui résiste)."""

    __tablename__ = "memory_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # « preference », « skill », « difficulty », « pedagogy » ou « content ».
    kind: Mapped[str] = mapped_column(String(12))
    domain: Mapped[str | None] = mapped_column(String(100), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    # « user » (écrit par le compte), « suggestion » (suggestion acceptée), « assistant ».
    source: Mapped[str] = mapped_column(String(12))
    suggestion_id: Mapped[int | None] = mapped_column(
        ForeignKey("suggestions.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LessonAdaptation(Base):
    """Version d'une leçon réécrite pour un compte (ses préférences, son niveau, sa demande).
    La leçon d'origine ne change pas ; chaque compte a au plus une adaptation par leçon."""

    __tablename__ = "lesson_adaptations"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    request: Mapped[str] = mapped_column(Text, default="")
    blocks: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AssistantMessage(Base):
    """Conversation d'un compte avec l'assistant (gardée d'une visite à l'autre).

    Sans cours : l'assistant global. Avec un cours : la discussion propre à ce cours (tuteur),
    séparée de la discussion globale.
    """

    __tablename__ = "assistant_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # « user » ou « assistant ».
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AIUsage(Base):
    """Un appel à une IA : jetons consommés et coût, pour le suivi des coûts (page Coûts).

    Le cours et le niveau sont gardés sans clé étrangère, avec leur titre : le coût d'un
    cours supprimé reste compté (il a bien été payé)."""

    __tablename__ = "ai_usage"
    __table_args__ = (Index("ix_ai_usage_context", "context_kind", "context_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    # Type de fournisseur (registry.KINDS), nom de la connexion et modèle utilisé.
    provider_kind: Mapped[str] = mapped_column(String(30))
    connection: Mapped[str] = mapped_column(String(100), default="", server_default="")
    # Connexion utilisée (sans clé étrangère, comme le cours : le coût reste après sa
    # suppression). Les coûts sont regroupés par connexion, pas par nom : la renommer ne crée
    # pas un nouveau fournisseur. None : appel enregistré avant ce suivi, regroupé par nom.
    connection_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model: Mapped[str] = mapped_column(String(200))
    # Usage : plan, lesson, test, exam, recap, review, framing, tutor, assistant…
    purpose: Mapped[str] = mapped_column(String(30), default="other", server_default="other")
    course_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    course_title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    level_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    level_title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    # Coût en dollars : donné par le fournisseur, ou calculé avec le tarif connu au moment de
    # l'appel ; None : tarif inconnu (calculé à l'affichage si un tarif est saisi depuis).
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_source: Mapped[str] = mapped_column(String(10), default="none", server_default="none")
    # Connexion partagée par un ami : son compte, qui paie (sans clé étrangère, comme la
    # connexion). None : payé par le compte lui-même.
    paid_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Contenu écrit à plusieurs (ai/pool.py), sans clé étrangère.
    context_kind: Mapped[str | None] = mapped_column(String(10), nullable=True)
    context_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Compte dont c'était le tour d'écrire (son IA, ou celle qu'un ami lui prête), sans clé
    # étrangère. None : hors d'un contenu à plusieurs, ou appel d'avant ce suivi.
    contributor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AIPrice(Base):
    """Tarif d'un modèle saisi par un compte (prioritaire sur tous les autres)."""

    __tablename__ = "ai_prices"
    __table_args__ = (UniqueConstraint("user_id", "model"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(200))
    # Dollars par million de jetons.
    input_per_mtok: Mapped[float] = mapped_column(Float)
    output_per_mtok: Mapped[float] = mapped_column(Float)


class PriceCatalog(Base):
    """Dernier relevé automatique des tarifs (usage/catalog.py) : une seule ligne, id 1."""

    __tablename__ = "price_catalog"

    id: Mapped[int] = mapped_column(primary_key=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # {modèle: {input_per_mtok, output_per_mtok, provider, current}}
    models: Mapped[dict[str, Any]] = mapped_column(JSON)


# --- Mécaniques d'apprentissage (XP, série, badges, carnet d'erreurs) -----------------


class LearnerSettings(Base):
    """Réglages d'apprentissage d'un compte : objectif du jour et fuseau horaire."""

    __tablename__ = "learner_settings"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    daily_goal: Mapped[int] = mapped_column(Integer, default=50, server_default="50")
    # Fuseau IANA : le « jour » de la série et de l'objectif est celui de l'apprenant.
    timezone: Mapped[str] = mapped_column(
        String(64), default="Europe/Paris", server_default="Europe/Paris"
    )


class XPEvent(Base):
    """Points gagnés : une ligne par gain, avec le jour local de l'apprenant."""

    __tablename__ = "xp_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Jour local (AAAA-MM-JJ) au moment du gain : série et objectif du jour.
    day: Mapped[str] = mapped_column(String(10), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    # lesson, replay, perfect, test, exam, recap, level, mistake_review, mistake_fixed
    reason: Mapped[str] = mapped_column(String(20))
    lesson_id: Mapped[int | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True
    )


class UserBadge(Base):
    """Badge obtenu (les règles sont dans learning/rules.py)."""

    __tablename__ = "user_badges"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Mistake(Base):
    """Exercice raté, à revoir : copie de l'exercice (la leçon peut être réécrite)."""

    __tablename__ = "mistakes"
    __table_args__ = (UniqueConstraint("user_id", "lesson_id", "block_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    # Repère de l'exercice dans la leçon : « 3 » ou « a3 » (version adaptée au compte).
    block_key: Mapped[str] = mapped_column(String(10))
    block: Mapped[dict[str, Any]] = mapped_column(JSON)
    # Réponse donnée, en texte (vide si l'exercice ne la décrit pas, comme un mini-jeu).
    given: Mapped[str] = mapped_column(Text, default="", server_default="")
    # open (à revoir) ou fixed (corrigée : juste deux fois de suite).
    status: Mapped[str] = mapped_column(String(10), default="open", server_default="open")
    # Bonnes réponses d'affilée en révision.
    streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    times_wrong: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Jour local à partir duquel l'erreur revient (AAAA-MM-JJ).
    due: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lesson: Mapped[Lesson] = relationship()


# --- Cartes de mémorisation (M10) ------------------------------------------------------


class Flashcard(Base):
    """Carte recto-verso d'un cours : question au recto, réponse au verso.

    `user_id` vide : carte du cours, vue par tous ses lecteurs (écrite par l'IA pour l'auteur,
    ou ajoutée par l'auteur). Sinon : carte personnelle d'un lecteur, vue par lui seul.
    """

    __tablename__ = "flashcards"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    # Leçon d'où vient la carte (vide : ajoutée à la main, ou leçon supprimée).
    lesson_id: Mapped[int | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True
    )
    front: Mapped[str] = mapped_column(Text)
    back: Mapped[str] = mapped_column(Text)
    # Indice montré au recto (facultatif).
    hint: Mapped[str] = mapped_column(Text, default="", server_default="")
    notion: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # « ai » (écrite par l'IA) ou « user » (ajoutée à la main).
    origin: Mapped[str] = mapped_column(String(10), default="ai", server_default="ai")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class FlashcardState(Base):
    """Où en est un compte sur une carte (répétition espacée). Pas de ligne : carte nouvelle."""

    __tablename__ = "flashcard_states"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    card_id: Mapped[int] = mapped_column(
        ForeignKey("flashcards.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # Intervalle actuel en jours (0 : à revoir dans la séance).
    interval: Mapped[float] = mapped_column(Float, default=0.0)
    # Facteur de facilité (SM-2) : multiplie l'intervalle quand la carte est sue.
    ease: Mapped[float] = mapped_column(Float, default=2.5)
    # Bonnes réponses d'affilée, et oublis depuis le début.
    reps: Mapped[int] = mapped_column(Integer, default=0)
    lapses: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# --- Culture générale (CUL-*) -------------------------------------------------------------


class TriviaQuestion(Base):
    """Question de culture générale écrite par l'IA, dans la banque commune à tous les comptes."""

    __tablename__ = "trivia_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Thème (voir culture/themes.py).
    theme: Mapped[str] = mapped_column(String(20), index=True)
    # Sujet précis demandé (« Les volcans ») ; vide pour une question de thème.
    subject: Mapped[str] = mapped_column(String(120), default="", server_default="")
    # Sujet normalisé (minuscules, sans accents) pour retrouver les questions d'un sujet.
    subject_key: Mapped[str] = mapped_column(String(120), default="", server_default="", index=True)
    # 1 facile, 2 moyen, 3 difficile.
    difficulty: Mapped[int] = mapped_column(Integer)
    # vrai_faux ou qcm.
    kind: Mapped[str] = mapped_column(String(10))
    question: Mapped[str] = mapped_column(Text)
    choices: Mapped[list[str]] = mapped_column(JSON)
    correct_index: Mapped[int] = mapped_column(Integer)
    # « Le saviez-vous ? » montré après la réponse.
    explanation: Mapped[str] = mapped_column(Text)
    # Passage de l'explication qui montre la réponse, choisi à la vérification (CUL-17).
    highlight: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Sujet de cours proposé par « En faire un cours ».
    topic: Mapped[str] = mapped_column(String(120), default="", server_default="")
    # Autres cours proposés, à une autre échelle (plus précis ou plus large).
    more_topics: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    # De quoi elle parle, d'après la vérification : la compare à celles qui lui ressemblent
    # (CUL-27). Vide pour une question d'avant les tags.
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    # Le même pour les questions qui font deviner la même chose sous une autre forme : jamais
    # ensemble dans une partie. Vide : aucune autre connue.
    fact: Mapped[str] = mapped_column(String(32), default="", server_default="", index=True)
    # Comparée par l'IA au reste de la banque (CUL-31). Faux pour une question d'avant.
    compared: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Texte normalisé de la question : écarte les doublons.
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    # active, hidden (retirée après signalements, ou écartée à la vérification) ou double
    # (mise de côté, une autre dit la même chose presque mot pour mot).
    status: Mapped[str] = mapped_column(String(10), default="active", server_default="active")
    # Supprimée par l'administrateur, mais déjà jouée : gardée pour les anciennes parties des
    # joueurs, plus montrée ailleurs (une question jamais jouée est vraiment effacée).
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Réponse confirmée par une vérification de l'IA (CUL-10). Les questions d'avant la
    # vérification sont vérifiées au moment d'être servies.
    checked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Fois où elle a été servie dans une partie (le défi du jour prend les moins servies).
    served: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # IA qui l'a écrite (« Gemini · gemini-3.5-flash ») ; vide : écrite à la main.
    ai: Mapped[str] = mapped_column(String(120), default="", server_default="")
    # Écrite par un humain, l'IA n'a fait que la vérifier ou corriger des détails (CUL-26).
    human: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TriviaTwin(Base):
    """Paire de questions rapprochée par « Chercher les doubles » (CUL-31), avec la confiance de
    l'IA. Gardée une fois décidée : la paire n'est pas redemandée."""

    __tablename__ = "trivia_twins"
    __table_args__ = (UniqueConstraint("question_id", "kept_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Celle à retirer (ou retirée), et celle qui reste.
    question_id: Mapped[int] = mapped_column(
        ForeignKey("trivia_questions.id", ondelete="CASCADE"), index=True
    )
    kept_id: Mapped[int] = mapped_column(
        ForeignKey("trivia_questions.id", ondelete="CASCADE"), index=True
    )
    # Quasi identiques : l'une est de trop. Sinon : même chose sous une autre forme.
    identical: Mapped[bool] = mapped_column(Boolean)
    # De 0 à 100.
    confidence: Mapped[int] = mapped_column(Integer)
    # waiting (à décider), retired, linked (gardées, jamais dans la même partie) ou apart
    # (gardées, sans lien).
    status: Mapped[str] = mapped_column(String(10), index=True)


class TriviaQuestionSubject(Base):
    """Question reprise pour un autre sujet précis que le sien (CUL-15) : elle sert aux deux,
    sans être copiée."""

    __tablename__ = "trivia_question_subjects"

    question_id: Mapped[int] = mapped_column(
        ForeignKey("trivia_questions.id", ondelete="CASCADE"), primary_key=True
    )
    subject_key: Mapped[str] = mapped_column(String(120), primary_key=True, index=True)
    subject: Mapped[str] = mapped_column(String(120))
    # Compte qui a rempli ce sujet : le voit dans « Quiz prêts » avant les autres.
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class TriviaSubject(Base):
    """Nom d'un sujet précis et sa place dans les thèmes (CUL-18). Les questions gardent le nom
    sous lequel elles ont été écrites : réunir ou séparer deux sujets n'y touche pas."""

    __tablename__ = "trivia_subjects"

    # Nom normalisé (voir culture/rules.py).
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    # Nom montré ; pour un autre nom d'un sujet, tel qu'il a été tapé.
    name: Mapped[str] = mapped_column(String(120))
    # Autre nom (ou faute de frappe) de ce sujet-là : le reste de la ligne ne sert pas.
    alias_of: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    # Thème général où il est rangé, et sujet plus large qui le contient (« Star Wars »).
    theme: Mapped[str] = mapped_column(String(20), default="", server_default="")
    parent_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Jugé personnel par l'IA (ou l'administrateur) : vu seulement par qui l'a joué ou rempli.
    personal: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Rangé par l'administrateur : l'IA ne le déplace plus.
    locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TriviaSubjectMove(Base):
    """Sujet déplacé par l'IA en rangeant un nouveau sujet : l'administrateur peut l'annuler."""

    __tablename__ = "trivia_subject_moves"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(120), index=True)
    from_theme: Mapped[str] = mapped_column(String(20))
    from_parent: Mapped[str | None] = mapped_column(String(120), nullable=True)
    to_theme: Mapped[str] = mapped_column(String(20))
    to_parent: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TriviaQuiz(Base):
    """Partie d'un compte (10 questions, ou le nombre choisi dans un salon)."""

    __tablename__ = "trivia_quizzes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # theme, mix, subject, daily, review ou room (partie jouée dans un salon).
    kind: Mapped[str] = mapped_column(String(10))
    theme: Mapped[str | None] = mapped_column(String(20), nullable=True)
    subject: Mapped[str] = mapped_column(String(120), default="", server_default="")
    # Jour local de création (AAAA-MM-JJ) : défi du jour.
    day: Mapped[str] = mapped_column(String(10), index=True)
    # Niveau du thème au début de la partie (parties de thème).
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Difficulté choisie au lancement (niveau, croissante, facile, moyen, difficile) ; vide
    # pour le défi du jour, les révisions et les parties d'avant ce choix.
    difficulty: Mapped[str] = mapped_column(String(10), default="", server_default="")
    question_ids: Mapped[list[int]] = mapped_column(JSON)
    # Difficulté de chaque question dans cette partie, dans le même ordre (une question facile
    # d'un sous-sujet est moyenne dans un thème) ; vide : celle de la question.
    levels: Mapped[list[int]] = mapped_column(JSON, default=list, server_default="[]")
    correct: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TriviaAnswer(Base):
    """Réponse d'un compte à une question d'une partie."""

    __tablename__ = "trivia_answers"
    __table_args__ = (UniqueConstraint("quiz_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    quiz_id: Mapped[int] = mapped_column(ForeignKey("trivia_quizzes.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(
        ForeignKey("trivia_questions.id", ondelete="CASCADE"), index=True
    )
    choice: Mapped[int] = mapped_column(Integer)
    correct: Mapped[bool] = mapped_column(Boolean)
    # Première réponse du compte à cette question : seule comptée dans « X % ont trouvé ».
    first: Mapped[bool] = mapped_column(Boolean)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TriviaProgress(Base):
    """Niveau d'un compte dans un thème (1 facile, 2 moyen, 3 difficile)."""

    __tablename__ = "trivia_progress"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    theme: Mapped[str] = mapped_column(String(20), primary_key=True)
    level: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class TriviaReview(Base):
    """Question ratée, à revoir (mêmes délais que le carnet d'erreurs)."""

    __tablename__ = "trivia_reviews"
    __table_args__ = (UniqueConstraint("user_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("trivia_questions.id", ondelete="CASCADE"))
    # open (à revoir), fixed (acquise : juste deux fois de suite) ou skipped (notée « pas
    # intéressante » : ne revient plus).
    status: Mapped[str] = mapped_column(String(10), default="open", server_default="open")
    streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    due: Mapped[str] = mapped_column(String(10))


class TriviaRating(Base):
    """Note d'intérêt d'un compte sur une question (CUL-13) : oriente ses révisions et ses
    prochaines parties."""

    __tablename__ = "trivia_ratings"
    __table_args__ = (UniqueConstraint("user_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("trivia_questions.id", ondelete="CASCADE"), index=True
    )
    # interessant, moyen ou pas_interessant.
    rating: Mapped[str] = mapped_column(String(20))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TriviaReport(Base):
    """Signalement d'une question (fausse, ambiguë…)."""

    __tablename__ = "trivia_reports"
    __table_args__ = (UniqueConstraint("user_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("trivia_questions.id", ondelete="CASCADE"), index=True
    )
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TriviaDaily(Base):
    """Défi du jour : les mêmes questions pour tous les comptes ce jour-là. Préparé la veille
    par un rédacteur (CUL-25), il peut être incomplet : le premier joueur le fait compléter."""

    __tablename__ = "trivia_daily"

    day: Mapped[str] = mapped_column(String(10), primary_key=True)
    question_ids: Mapped[list[int]] = mapped_column(JSON)
    # Rédacteurs qui ont vu les réponses d'avance : hors du classement de ce défi.
    seen_by: Mapped[list[int]] = mapped_column(JSON, default=list, server_default="[]")


class QuizRoom(Base):
    """Salon de quiz entre amis (SAL-*) : une partie en direct, les mêmes questions au même
    moment pour tous. Le temps qui passe fait avancer la partie à la lecture de l'état
    (`rooms/service.sync`) : rien ne tourne en arrière-plan entre deux requêtes."""

    __tablename__ = "quiz_rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Code à donner aux amis (voir rooms/rules.py).
    code: Mapped[str] = mapped_column(String(6), unique=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Questions de la partie : theme, mix ou subject.
    kind: Mapped[str] = mapped_column(String(10))
    theme: Mapped[str | None] = mapped_column(String(20), nullable=True)
    subject: Mapped[str] = mapped_column(String(120), default="", server_default="")
    # croissante, facile, moyen ou difficile (voir culture/rules.py).
    difficulty: Mapped[str] = mapped_column(
        String(10), default="croissante", server_default="croissante"
    )
    # Nombre de questions de la prochaine partie.
    question_count: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    # Secondes pour répondre à une question.
    seconds: Mapped[int] = mapped_column(Integer)
    # Secondes de correction avant la question suivante ; 0 : l'hôte passe à la main.
    reveal_seconds: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    # Participatif : les IA des joueurs d'accord écrivent à tour de rôle (rooms/writing.py),
    # au lieu de celle de l'hôte.
    shared_ai: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Joueur dont l'IA écrit (ou a écrit) les questions, en participatif.
    writer_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # lobby, writing (un joueur écrit sa part), preparing, prepared (questions prêtes, l'hôte
    # commence quand il veut), running ou finished.
    status: Mapped[str] = mapped_column(String(10), default="lobby", server_default="lobby")
    # Pourquoi la dernière préparation a échoué (montré dans le salon).
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    question_ids: Mapped[list[int]] = mapped_column(JSON, default=list, server_default="[]")
    # Difficulté de chaque question, dans le même ordre (voir TriviaQuiz.levels).
    levels: Mapped[list[int]] = mapped_column(JSON, default=list, server_default="[]")
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # ready (compte à rebours), question ou reveal (bonne réponse montrée).
    phase: Mapped[str] = mapped_column(String(10), default="ready", server_default="ready")
    phase_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    phase_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Dernière activité : un vieux salon est effacé.
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class QuizRoomPlayer(Base):
    """Compte présent dans un salon, avec son score de la partie en cours (ou finie)."""

    __tablename__ = "quiz_room_players"

    room_id: Mapped[int] = mapped_column(
        ForeignKey("quiz_rooms.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # Sa partie de culture G (réponses, « À revoir ») ; vide : il attend la prochaine partie.
    quiz_id: Mapped[int | None] = mapped_column(
        ForeignKey("trivia_quizzes.id", ondelete="SET NULL"), nullable=True
    )
    score: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Choix pas encore validé à la question affichée, et depuis quand (horloge du serveur).
    pick: Mapped[int | None] = mapped_column(Integer, nullable=True)
    picked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Points de la question en cours (déjà dans `score`).
    last_points: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # XP gagnés à la fin de la partie.
    xp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QuizRoomInvite(Base):
    """Invitation d'un compte (par son pseudo) dans un salon, effacée quand il répond."""

    __tablename__ = "quiz_room_invites"

    room_id: Mapped[int] = mapped_column(
        ForeignKey("quiz_rooms.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    from_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Friendship(Base):
    """Lien entre deux comptes (AMI-*) : une seule ligne par paire, `low_id` < `high_id`, quel
    que soit celui qui a demandé."""

    __tablename__ = "friendships"
    __table_args__ = (CheckConstraint("low_id < high_id", name="friendships_order"),)

    low_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    high_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # pending, accepted ou declined (gardé pour ne pas être redemandé tout de suite).
    status: Mapped[str] = mapped_column(String(10), default="pending", server_default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CloudJob(Base):
    """Script de l'IA lancé sur une instance OVH jetable (INS-*), réservé à l'administrateur.

    États : pending (en attente), creating, running, done, failed. Le coût est le temps
    d'instance active observé × le prix horaire (une minute au moins)."""

    __tablename__ = "cloud_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    purpose: Mapped[str] = mapped_column(String(40), default="script")
    script: Mapped[str] = mapped_column(Text)
    minutes: Mapped[int] = mapped_column(Integer)
    packages: Mapped[list[str]] = mapped_column(JSON, default=list)
    instance_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    eur_per_hour: Mapped[float] = mapped_column(Float)
    estimate_eur: Mapped[float] = mapped_column(Float)
    cost_eur: Mapped[float | None] = mapped_column(Float, nullable=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    active_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Session GPU (purpose « gpu ») : modèle servi, adresse, clé chiffrée, connexion d'IA créée.
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    endpoint: Mapped[str | None] = mapped_column(String(300), nullable=True)
    secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    connection_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # GPU d'OVH de la session (nom, « h100-380 »).
    flavor: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Démarrage prévu d'une session GPU (téléchargement et chargement des poids), en minutes.
    start_minutes: Mapped[int] = mapped_column(Integer, default=45, server_default="45")
    # Qui a demandé l'instance (« admin » : à la main ; « ia » : une IA) et pourquoi.
    origin: Mapped[str] = mapped_column(String(20), default="admin", server_default="admin")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class Workshop(Base):
    """Préparation approfondie d'un exercice (atelier) : l'IA analyse la vraie image avec des
    outils (zoom, métadonnées, contraste…) lancés hors de l'API, puis réécrit le corrigé.
    Plus longue et plus chère : proposée à l'auteur avec une estimation, lancée après son
    accord (ou d'office si son réglage `workshop_auto` le permet)."""

    __tablename__ = "workshops"
    __table_args__ = (UniqueConstraint("lesson_id", "block_index"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    block_index: Mapped[int] = mapped_column(Integer)
    # proposed, running, done, failed ou declined.
    status: Mapped[str] = mapped_column(String(12), default="proposed")
    # Pourquoi l'IA qui a écrit la leçon propose une préparation approfondie.
    reason: Mapped[str] = mapped_column(Text)
    # Estimation montrée avant l'accord : appels, jetons, coût, minutes.
    estimate: Mapped[dict[str, Any]] = mapped_column(JSON)
    # Journal des étapes (outil, ce que l'IA a trouvé), montré après coup.
    steps: Mapped[list[Any]] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SavedIdea(Base):
    """Idée de cours gardée pour plus tard (CRS-12) : rien n'est généré tant que l'élève
    ne lance pas le cours."""

    __tablename__ = "saved_ideas"
    __table_args__ = (UniqueConstraint("user_id", "topic_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    topic: Mapped[str] = mapped_column(String(200))
    # Sujet normalisé (minuscules, espaces réduits) : une idée n'est gardée qu'une fois.
    topic_key: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    # creation (idées de la page de création), culture (Culture G), manuel (sujet tapé)
    source: Mapped[str] = mapped_column(String(20), default="manuel", server_default="manuel")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CoachSession(Base):
    """Révision menée par l'assistant (ASR-*) : l'IA conduit toute la révision d'un cours,
    ou d'un de ses niveaux / chapitres, au rythme choisi (rapide, normal, approfondi) et au
    niveau de l'élève ; elle explique, rappelle les leçons et pose des exercices."""

    __tablename__ = "coach_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    # Niveau ou chapitre révisé ; None : tout le cours.
    level_id: Mapped[int | None] = mapped_column(
        ForeignKey("course_levels.id", ondelete="CASCADE"), nullable=True
    )
    # Petit chapitre (section) révisé, dans le chapitre `level_id` ; None : tout le chapitre.
    module_id: Mapped[int | None] = mapped_column(
        ForeignKey("modules.id", ondelete="CASCADE"), nullable=True
    )
    # « rapide », « normal » ou « approfondi » ; modifiable pendant la séance.
    pace: Mapped[str] = mapped_column(String(12), default="normal")
    # Ce que l'élève veut travailler (facultatif), dit au départ.
    goal: Mapped[str] = mapped_column(Text, default="", server_default="")
    # « active » ou « done » (bilan fait, ou séance close par l'élève).
    status: Mapped[str] = mapped_column(String(10), default="active", server_default="active")
    # « diagnostic » (faire le point : échange, petit test) puis « revision » (suivre le plan) ;
    # new_session la donne toujours (les séances d'avant la migration sont en « revision »).
    phase: Mapped[str] = mapped_column(String(12), default="revision", server_default="revision")
    # Plan de révision de l'IA : [{lesson_id, priority, reason}] dans l'ordre ; None avant.
    plan: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    # Ancienne fiche de révision (Markdown), gardée telle quelle jusqu'à sa réécriture.
    sheet: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Fiche de révision mise en page pour le PDF (voir coach.extras.SheetDoc), écrite par l'IA
    # et modifiable en discutant ; None avant.
    sheet_doc: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # « seance » : révision d'une partie ; « point » : le point de départ sur tout le cours
    # (échange + petit test), fait une fois et repris par chaque séance.
    kind: Mapped[str] = mapped_column(String(10), default="seance", server_default="seance")
    # Point : bilan de l'élève sur tout le cours (niveau, acquis, points faibles, attentes),
    # écrit par l'IA à la fin du point ; None avant.
    assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Niveau actuel de l'élève sur la partie révisée, mis à jour par l'IA au fil des réponses.
    level_now: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Mini cours de révision : {title, blocks, test, best: {correct, total} | None, awarded}.
    mini: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # IA choisie dans la discussion (une des IA de secours du compte) ; None : celle des
    # réglages (voir app/ai/routes.py, use_provider).
    ai_connection_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_connections.id", ondelete="SET NULL"), nullable=True
    )
    ai_model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Cours à plusieurs auteurs : auteur dont c'est le tour de prêter son IA à cette séance.
    ai_payer_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # Leçons déjà passées en revue pendant la séance (ids).
    covered: Mapped[list[int]] = mapped_column(JSON, default=list)
    correct: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    answered: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    turns: Mapped[list["CoachTurn"]] = relationship(
        order_by="CoachTurn.id", cascade="all, delete-orphan"
    )


class CoachTurn(Base):
    """Un tour de la révision : message de l'assistant (avec ses blocs) ou de l'élève (avec
    les résultats des exercices du tour précédent)."""

    __tablename__ = "coach_turns"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("coach_sessions.id", ondelete="CASCADE"), index=True
    )
    # « assistant » ou « user ».
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Assistant : blocs validés (voir courses/blocks.py), affichés sous le message.
    blocks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # Assistant : leçons du cours dont parle ce tour ; réponses rapides proposées.
    lesson_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    suggestions: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Élève : résultats des exercices du tour précédent [{index, correct, given}].
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Exercise(Base):
    """Exercice à faire avec l'aide de l'assistant (EXE-*) : un énoncé et un dossier de
    fichiers propres à l'exercice. L'assistant conseille et aide en cas de difficulté ; il ne
    fait l'exercice à la place de l'élève que sur sa demande explicite.

    Ceux de l'auteur du cours sont partagés avec ses lecteurs (énoncé et fichiers du sujet,
    jamais la discussion ni le travail) ; ceux qu'un lecteur ajoute restent à lui."""

    __tablename__ = "exercises"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    statement: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Petit chapitre (module) dont parle l'exercice, s'il y en a un.
    module_id: Mapped[int | None] = mapped_column(
        ForeignKey("modules.id", ondelete="SET NULL"), nullable=True
    )
    # Chapitre détecté par l'IA (vrai) ou choisi à la main par l'élève (faux, jamais remplacé).
    module_auto: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Exercice dont celui-ci est la suite (ou sur lequel il s'appuie).
    follows_id: Mapped[int | None] = mapped_column(
        ForeignKey("exercises.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ExerciseFile(Base):
    """Fichier du dossier d'un exercice. `role` : « sujet » (énoncé, données, consignes du
    prof : partagé avec le cours) ou « travail » (ce que l'élève a fait : à lui seul, sauf
    partage de l'exercice). Le fichier est gardé tel quel (téléchargeable) avec son texte."""

    __tablename__ = "exercise_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))
    filename: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(20))
    media_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    # Texte lu dans le fichier ; None : fichier binaire (image, archive…).
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ExerciseWork(Base):
    """Où en est un compte sur un exercice (« a_faire », « en_cours », « fait »)."""

    __tablename__ = "exercise_work"

    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(10), default="a_faire")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ExerciseMessage(Base):
    """Message de la discussion d'un compte avec l'assistant d'un exercice."""

    __tablename__ = "exercise_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # « user » ou « assistant ».
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    # Élève : il a demandé explicitement la solution complète (bouton dédié).
    # Assistant : il a donné la solution complète (seulement après une telle demande).
    solution: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Assistant : outils lancés pour répondre [{tool, args, output}].
    tools: Mapped[list[Any]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ExerciseShare(Base):
    """Partage à part d'un exercice : `owner_id` montre sa discussion, son travail et son
    avancement à `user_id`, qui doit déjà avoir accès au cours."""

    __tablename__ = "exercise_shares"

    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), primary_key=True
    )
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
