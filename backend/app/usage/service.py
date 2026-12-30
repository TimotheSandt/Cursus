"""Synthèse des coûts d'un compte et estimation du coût d'un cours avant sa création."""

import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.registry import KINDS
from app.models import AIConnection, AIPrice, AIUsage, Course, CourseLevel, Lesson, Module, User
from app.usage.carbon import footprint
from app.usage.pricing import SUBSCRIPTION_KINDS, Price, custom_price, find_price

# Libellés des usages, pour l'affichage.
PURPOSES: dict[str, str] = {
    "plan": "Plans",
    "lesson": "Leçons",
    "test": "Tests de module",
    "exam": "Examens",
    "recap": "Résumés express",
    "review": "Relectures",
    # Relecture d'une section, d'un niveau ou du cours entier, à part : un appel lit plusieurs
    # leçons, il fausserait la moyenne par leçon de l'estimation.
    "review_scope": "Relectures d'ensemble",
    "framing": "Cadrage",
    "tutor": "Tuteur",
    "assistant": "Assistant",
    "papers": "Papiers scientifiques",
    "sources": "Classement des sources",
    "publication": "Vérification avant publication",
    "suggestion": "Suggestions",
    "adaptation": "Leçons adaptées",
    "ideas": "Idées de cours",
    "culture": "Culture générale",
    "cards": "Cartes de mémorisation",
    "grading": "Corrections de réponses ouvertes",
    "workshop": "Atelier (préparations approfondies)",
    "coach": "Révisions avec l'assistant",
    "exercise": "Aide aux exercices",
    "connection_test": "Essais d'une IA prêtée",
    "other": "Autre",
}


def custom_prices(session: Session, user_id: int) -> dict[str, Price]:
    rows = session.scalars(select(AIPrice).where(AIPrice.user_id == user_id))
    return {r.model: Price(r.input_per_mtok, r.output_per_mtok) for r in rows}


def row_cost(row: AIUsage, custom: dict[str, Price]) -> float | None:
    """Coût d'un appel : celui du fournisseur (ou zéro en local), sinon le tarif saisi par le
    compte, sinon celui du jour de l'appel (un nouveau relevé ne change pas le passé). Sans
    tarif ce jour-là : le tarif actuel, sinon inconnu. « share » : figé au tarif de celui qui
    paie."""
    if row.cost_source in ("provider", "free", "share"):
        return row.cost_usd
    if row.cost_source == "price" and row.cost_usd is not None:
        own = custom_price(row.model, custom)
        return own.cost(row.input_tokens, row.output_tokens) if own else row.cost_usd
    price = find_price(row.model, custom)
    return price.cost(row.input_tokens, row.output_tokens) if price else None


@dataclass
class Totals:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    # Dépensé en argent (clés API).
    cost_usd: float = 0.0
    # Équivalent au tarif de l'API des appels inclus dans un abonnement (déjà payé).
    included_usd: float = 0.0
    # Payé par un ami qui partage sa connexion avec ce compte.
    offered_usd: float = 0.0
    # Appels dont le coût est inconnu (modèle sans tarif).
    unpriced_calls: int = 0
    # Estimation de l'énergie et des émissions (voir app/usage/carbon.py).
    energy_wh: float = 0.0
    co2_g: float = 0.0

    def add(self, row: AIUsage, cost: float | None) -> None:
        self.calls += 1
        self.input_tokens += row.input_tokens
        self.output_tokens += row.output_tokens
        impact = footprint(row.model, row.input_tokens, row.output_tokens)
        self.energy_wh += impact.energy_wh
        self.co2_g += impact.co2_g
        if cost is None:
            self.unpriced_calls += 1
        elif row.paid_by_id is not None or row.cost_source == "share":  # payeur perdu à l'import
            self.offered_usd += cost
        elif row.provider_kind in SUBSCRIPTION_KINDS:
            self.included_usd += cost
        else:
            self.cost_usd += cost


@dataclass
class ModelLine:
    model: str
    totals: Totals = field(default_factory=Totals)


@dataclass
class ProviderLine:
    kind: str
    connection: str
    # Connexion du compte ; None : appels anciens, regroupés par nom.
    connection_id: int | None = None
    totals: Totals = field(default_factory=Totals)
    models: dict[str, ModelLine] = field(default_factory=dict)


@dataclass
class LevelLine:
    level_id: int | None
    title: str
    level: str | None
    totals: Totals = field(default_factory=Totals)


@dataclass
class CourseLine:
    course_id: int
    title: str
    exists: bool
    totals: Totals = field(default_factory=Totals)
    levels: dict[int | None, LevelLine] = field(default_factory=dict)
    purposes: dict[str, Totals] = field(default_factory=dict)


@dataclass
class Summary:
    total: Totals
    providers: list[ProviderLine]
    courses: list[CourseLine]
    purposes: dict[str, Totals]
    days: dict[str, Totals]
    # Appels hors cours (tuteur sans cours, assistant, cadrage avant création…).
    outside_courses: Totals
    unpriced_models: list[str]
    # Dépensé par des amis avec les connexions que ce compte partage.
    shared: list["SharedLine"]


@dataclass
class SharedLine:
    username: str
    connection: str
    calls: int
    cost_usd: float


_KIND_LABELS = {k.name: k.label for k in KINDS}


def connection_names(session: Session, user_id: int) -> dict[int, str]:
    """Nom actuel des connexions du compte, comme l'affiche l'IA (son nom, sinon celui du
    fournisseur)."""
    rows = session.execute(
        select(AIConnection.id, AIConnection.kind, AIConnection.label).where(
            AIConnection.user_id == user_id
        )
    ).all()
    return {id_: label or _KIND_LABELS.get(kind, kind) for id_, kind, label in rows}


def shared_costs(session: Session, user_id: int, days: int | None) -> list[SharedLine]:
    """Ce que des amis ont dépensé avec les connexions de ce compte : montants seulement, pas
    ce qu'ils en ont fait."""
    stmt = (
        select(
            User.username,
            AIUsage.connection_id,
            func.count(AIUsage.id),
            func.coalesce(func.sum(AIUsage.cost_usd), 0.0),
            func.max(AIUsage.provider_kind),
        )
        .join(User, User.id == AIUsage.user_id)
        .where(AIUsage.paid_by_id == user_id)
        .group_by(User.id, User.username, AIUsage.connection_id)
    )
    if days is not None:
        stmt = stmt.where(AIUsage.created_at >= datetime.now(UTC) - timedelta(days=days))
    names = connection_names(session, user_id)
    lines = [
        SharedLine(
            username or "?", names.get(conn_id or 0, _KIND_LABELS.get(kind, kind)), calls, cost
        )
        for username, conn_id, calls, cost, kind in session.execute(stmt)
    ]
    return sorted(lines, key=lambda line: -line.cost_usd)


def summary(session: Session, user_id: int, days: int | None = None) -> Summary:
    """Coûts du compte, sur les `days` derniers jours (None : depuis le début)."""
    stmt = select(AIUsage).where(AIUsage.user_id == user_id).order_by(AIUsage.id)
    if days is not None:
        stmt = stmt.where(AIUsage.created_at >= datetime.now(UTC) - timedelta(days=days))
    rows = list(session.scalars(stmt))
    custom = custom_prices(session, user_id)
    course_ids = {r.course_id for r in rows if r.course_id is not None}
    # Titres actuels des cours encore présents (le titre change après le plan).
    titles = (
        dict(
            session.execute(
                select(Course.id, Course.title).where(
                    Course.id.in_(course_ids), Course.user_id == user_id
                )
            ).all()
        )
        if course_ids
        else {}
    )

    names = connection_names(session, user_id)

    total = Totals()
    outside = Totals()
    providers: dict[tuple[str, str | int], ProviderLine] = {}
    courses: dict[int, CourseLine] = {}
    purposes: dict[str, Totals] = defaultdict(Totals)
    per_day: dict[str, Totals] = defaultdict(Totals)
    unpriced: set[str] = set()
    for row in rows:
        cost = row_cost(row, custom)
        if cost is None:
            unpriced.add(row.model)
        total.add(row, cost)
        purposes[row.purpose].add(row, cost)
        per_day[row.created_at.date().isoformat()].add(row, cost)
        # Par connexion, pas par nom : une connexion renommée garde une seule ligne, sous son
        # nom actuel (ou le dernier enregistré si elle a été supprimée).
        key = (
            row.provider_kind,
            row.connection if row.connection_id is None else row.connection_id,
        )
        provider = providers.setdefault(
            key, ProviderLine(row.provider_kind, row.connection, row.connection_id)
        )
        provider.connection = names.get(row.connection_id or 0, row.connection)
        provider.totals.add(row, cost)
        provider.models.setdefault(row.model, ModelLine(row.model)).totals.add(row, cost)
        if row.course_id is None:
            outside.add(row, cost)
            continue
        course = courses.setdefault(
            row.course_id,
            CourseLine(
                row.course_id,
                titles.get(row.course_id) or row.course_title or f"Cours {row.course_id}",
                row.course_id in titles,
            ),
        )
        course.totals.add(row, cost)
        course.purposes.setdefault(row.purpose, Totals()).add(row, cost)
        level = course.levels.setdefault(
            row.level_id,
            LevelLine(row.level_id, row.level_title or "Tout le cours", row.level),
        )
        level.totals.add(row, cost)

    def spent(t: Totals) -> float:
        return t.cost_usd + t.included_usd + t.offered_usd

    return Summary(
        total=total,
        providers=sorted(providers.values(), key=lambda p: -spent(p.totals)),
        courses=sorted(courses.values(), key=lambda c: -spent(c.totals)),
        purposes=dict(purposes),
        days=dict(sorted(per_day.items())),
        outside_courses=outside,
        unpriced_models=sorted(unpriced),
        shared=shared_costs(session, user_id, days),
    )


# --- Estimation avant création -------------------------------------------------------------

# Jetons moyens par appel (entrée, sortie) quand le compte n'a pas encore d'historique.
# Ordres de grandeur d'un appel avec sortie JSON structurée ; l'historique les remplace dès
# qu'il y a assez d'appels.
DEFAULT_TOKENS: dict[str, tuple[int, int]] = {
    "outline": (2_000, 1_500),
    "plan": (3_000, 2_500),
    "lesson": (4_000, 5_000),
    "test": (3_500, 3_500),
    "exam": (5_000, 6_000),
    "recap": (3_500, 3_500),
    "review": (6_000, 1_500),
    "papers": (2_500, 600),
}
# Relecture d'ensemble (section, niveau ou cours) : mêmes bornes que courses.review (8 leçons
# jugées par appel, environ 75 000 jetons lus au plus), consigne et rapport en plus du contenu.
SCOPE_TARGETS_PER_CALL = 8
SCOPE_MAX_INPUT_TOKENS = 75_000
SCOPE_PROMPT_TOKENS = 1_500
# Hypothèse : avec des allers-retours, environ une étape sur quatre est réécrite puis relue
# (une relecture de plus, avec tout l'ensemble en contexte). Les réécritures elles-mêmes ne
# sont pas comptées (comme pour la relecture par leçon).
SCOPE_REWRITTEN_SHARE = 0.25

# Étapes moyennes d'un niveau sans historique : 3 modules de 3 leçons, un test par module,
# un résumé express et un examen.
DEFAULT_STEPS: dict[str, float] = {"lesson": 9, "test": 3, "recap": 1, "exam": 1}
# Appels comptés par l'historique : au moins autant pour remplacer la valeur par défaut.
MIN_SAMPLES = 3
HISTORY_LIMIT = 300


@dataclass(frozen=True)
class AIChoice:
    """IA d'un rôle, vue par l'estimation."""

    label: str
    kind: str
    model: str


@dataclass
class EstimateLine:
    role: str  # main, light, review
    label: str
    model: str
    calls: float = 0
    input_tokens: float = 0
    output_tokens: float = 0
    cost_usd: float | None = 0.0
    included: bool = False  # abonnement : déjà payé

    @property
    def co2_g(self) -> float:
        return footprint(self.model, self.input_tokens, self.output_tokens).co2_g

    @property
    def energy_wh(self) -> float:
        return footprint(self.model, self.input_tokens, self.output_tokens).energy_wh


@dataclass
class Estimate:
    lines: list[EstimateLine]

    @property
    def input_tokens(self) -> int:
        return round(sum(line.input_tokens for line in self.lines))

    @property
    def output_tokens(self) -> int:
        return round(sum(line.output_tokens for line in self.lines))

    @property
    def cost_usd(self) -> float:
        return sum(line.cost_usd or 0.0 for line in self.lines if not line.included)

    @property
    def included_usd(self) -> float:
        return sum(line.cost_usd or 0.0 for line in self.lines if line.included)

    @property
    def co2_g(self) -> float:
        return sum(line.co2_g for line in self.lines)

    @property
    def energy_wh(self) -> float:
        return sum(line.energy_wh for line in self.lines)

    @property
    def unpriced(self) -> list[str]:
        return sorted({line.model for line in self.lines if line.cost_usd is None})


@dataclass
class EstimateResult:
    plan: Estimate
    full: Estimate
    levels: int
    steps_per_level: dict[str, float]
    # « history » : moyennes du compte ; « defaults » : valeurs par défaut ; « mixed ».
    basis: str


def _token_averages(session: Session, user_id: int) -> tuple[dict[str, tuple[float, float]], int]:
    """Jetons moyens par appel et par usage, d'après les derniers appels du compte. Le plan
    du cours (découpage) et celui d'un niveau partagent l'usage « plan »."""
    rows = session.execute(
        select(AIUsage.purpose, AIUsage.input_tokens, AIUsage.output_tokens)
        .where(AIUsage.user_id == user_id)
        .order_by(AIUsage.id.desc())
        .limit(HISTORY_LIMIT)
    ).all()
    sums: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for purpose, tokens_in, tokens_out in rows:
        s = sums[purpose]
        s[0] += 1
        s[1] += tokens_in
        s[2] += tokens_out
    averages: dict[str, tuple[float, float]] = {}
    used = 0
    for key, default in DEFAULT_TOKENS.items():
        found = sums.get("plan" if key == "outline" else key)
        if found and found[0] >= MIN_SAMPLES:
            averages[key] = (found[1] / found[0], found[2] / found[0])
            used += 1
        else:
            averages[key] = (float(default[0]), float(default[1]))
    return averages, used


def _steps_per_level(session: Session, user_id: int) -> tuple[dict[str, float], bool]:
    """Étapes moyennes par niveau dans les cours déjà planifiés du compte."""
    planned = (
        select(func.count(CourseLevel.id))
        .join(Course)
        .where(Course.user_id == user_id, CourseLevel.status == "ready")
    )
    level_count = session.scalar(planned) or 0
    if level_count == 0:
        return dict(DEFAULT_STEPS), False
    counts = dict(
        session.execute(
            select(Lesson.kind, func.count(Lesson.id))
            .join(Module, Lesson.module_id == Module.id)
            .join(CourseLevel, Module.level_id == CourseLevel.id)
            .join(Course, CourseLevel.course_id == Course.id)
            .where(Course.user_id == user_id, CourseLevel.status == "ready")
            .group_by(Lesson.kind)
        ).all()
    )
    return {k: counts.get(k, 0) / level_count for k in DEFAULT_STEPS}, True


def _line(
    lines: dict[str, EstimateLine],
    role: str,
    ai: AIChoice,
    custom: dict[str, Price],
    calls: float,
    tokens: tuple[float, float],
) -> None:
    line = lines.setdefault(
        role,
        EstimateLine(role, ai.label, ai.model, included=ai.kind in SUBSCRIPTION_KINDS),
    )
    tokens_in, tokens_out = calls * tokens[0], calls * tokens[1]
    line.calls += calls
    line.input_tokens += tokens_in
    line.output_tokens += tokens_out
    if ai.kind == "ollama":
        return
    price = find_price(ai.model, custom)
    if price is None or line.cost_usd is None:
        line.cost_usd = None
    else:
        line.cost_usd += price.cost(round(tokens_in), round(tokens_out))


def _scope_reviews(
    scope: str,
    level_count: int,
    steps: dict[str, float],
    tokens: dict[str, tuple[float, float]],
    iterations: int,
) -> list[tuple[float, float, float]]:
    """Relectures d'ensemble d'un cours : (appels, jetons lus et écrits par appel), par
    ensemble relu. Chaque appel lit tout l'ensemble (le contenu écrit : sortie des étapes,
    plafonné comme dans courses.review) et rend un avis par étape jugée."""
    per_level = sum(steps.values())
    content = sum(count * tokens[kind][1] for kind, count in steps.items())
    if scope == "cours":
        # Un seul ensemble : tout le cours.
        groups = [(per_level * level_count, content * level_count)]
    elif scope == "section":
        # Une section par test de module, plus le résumé express et l'examen.
        sections = max(1.0, steps.get("test", 0) + steps.get("recap", 0) + steps.get("exam", 0))
        groups = [(per_level / sections, content / sections)] * round(sections * level_count)
    else:
        groups = [(per_level, content)] * level_count
    review_out = tokens["review"][1]
    out: list[tuple[float, float, float]] = []
    for judged, size in groups:
        if judged <= 0:
            continue
        read = min(size, SCOPE_MAX_INPUT_TOKENS) + SCOPE_PROMPT_TOKENS
        calls = math.ceil(judged / SCOPE_TARGETS_PER_CALL)
        out.append((calls, read, judged / calls * review_out))
        if iterations > 0:
            again = judged * SCOPE_REWRITTEN_SHARE
            calls = math.ceil(again / SCOPE_TARGETS_PER_CALL)
            out.append((calls, read, again / calls * review_out))
    return out


def estimate(
    session: Session,
    user_id: int,
    *,
    levels: Iterable[str],
    main: AIChoice,
    light: AIChoice | None = None,
    light_levels: frozenset[str] = frozenset(),
    review: AIChoice | None = None,
    review_auto: bool = False,
    review_scope: str = "lecon",
    review_iterations: int = 0,
    use_papers: bool = False,
) -> EstimateResult:
    """Coût probable d'un cours sur ces niveaux : tout de suite (découpage et plans des
    niveaux) et pour le cours complet (leçons, tests, résumés, examens, relectures)."""
    level_list = list(levels)
    custom = custom_prices(session, user_id)
    tokens, from_history = _token_averages(session, user_id)
    steps, steps_known = _steps_per_level(session, user_id)

    plan_lines: dict[str, EstimateLine] = {}
    _line(plan_lines, "main", main, custom, 1, tokens["outline"])
    _line(plan_lines, "main", main, custom, len(level_list), tokens["plan"])
    if use_papers:
        # Requête de recherche puis choix des papiers du cours.
        _line(plan_lines, "main", main, custom, 2, tokens["papers"])

    full_lines: dict[str, EstimateLine] = {
        role: EstimateLine(
            line.role,
            line.label,
            line.model,
            line.calls,
            line.input_tokens,
            line.output_tokens,
            line.cost_usd,
            line.included,
        )
        for role, line in plan_lines.items()
    }
    for level in level_list:
        for kind, count in steps.items():
            writer = (
                light if light is not None and kind != "exam" and level in light_levels else None
            )
            role, ai = ("light", writer) if writer is not None else ("main", main)
            _line(full_lines, role, ai, custom, count, tokens[kind])
            if review is not None and review_auto and review_scope == "lecon":
                _line(full_lines, "review", review, custom, count, tokens["review"])
    if review is not None and review_auto and review_scope != "lecon":
        for calls, read, written in _scope_reviews(
            review_scope, len(level_list), steps, tokens, review_iterations
        ):
            _line(full_lines, "review", review, custom, calls, (read, written))

    order = {"main": 0, "light": 1, "review": 2}
    basis = (
        "history"
        if from_history == len(DEFAULT_TOKENS) and steps_known
        else ("mixed" if from_history or steps_known else "defaults")
    )
    return EstimateResult(
        plan=Estimate(sorted(plan_lines.values(), key=lambda line: order[line.role])),
        full=Estimate(sorted(full_lines.values(), key=lambda line: order[line.role])),
        levels=len(level_list),
        steps_per_level=steps,
        basis=basis,
    )


def estimate_calls(
    session: Session, user_id: int, ai: AIChoice, calls: float, tokens: tuple[float, float]
) -> Estimate:
    """Coût probable de `calls` appels de `tokens` (entrée, sortie) chacun, avec cette IA."""
    lines: dict[str, EstimateLine] = {}
    _line(lines, "main", ai, custom_prices(session, user_id), calls, tokens)
    return Estimate(list(lines.values()))
