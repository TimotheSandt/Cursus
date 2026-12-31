"""Coûts des IA du compte : synthèse (page Coûts), estimation avant création, tarifs saisis."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.base import Provider
from app.ai.roles import AISet, LabeledProvider, label_of
from app.ai.routes import require_ai
from app.auth.routes import UserDep
from app.courses.schemas import LEVEL_ORDER, CourseFormatIn, Level
from app.db import get_session
from app.models import AIPrice
from app.usage import carbon, service
from app.usage.pricing import SUBSCRIPTION_KINDS, is_live, known_prices, prices_date

router = APIRouter(prefix="/api/usage")

SessionDep = Annotated[Session, Depends(get_session)]
AIDep = Annotated[AISet, Depends(require_ai)]


class TotalsOut(BaseModel):
    calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    included_usd: float
    offered_usd: float
    unpriced_calls: int
    energy_wh: float
    co2_g: float


class CarbonSourceOut(BaseModel):
    title: str
    url: str


class CarbonInfoOut(BaseModel):
    """Hypothèses de l'estimation carbone, pour les afficher à côté des chiffres."""

    method_date: str = carbon.METHOD_DATE
    grid_g_per_kwh: float = carbon.GRID_G_PER_KWH
    wh_per_ktok: dict[str, float] = carbon.CLASS_WH_PER_KTOK
    input_share: float = carbon.INPUT_SHARE
    sources: list[CarbonSourceOut] = [CarbonSourceOut(**s) for s in carbon.SOURCES]


def _totals(t: service.Totals) -> TotalsOut:
    return TotalsOut(**vars(t))


class ModelOut(BaseModel):
    model: str
    totals: TotalsOut


class ProviderOut(BaseModel):
    kind: str
    connection: str
    # Connexion du compte (None : appels anciens, regroupés par nom).
    connection_id: int | None = None
    # Abonnement : coût affiché à titre indicatif (équivalent API), déjà payé.
    subscription: bool
    totals: TotalsOut
    models: list[ModelOut]


class LevelOut(BaseModel):
    level_id: int | None
    title: str
    level: str | None
    totals: TotalsOut


class PurposeOut(BaseModel):
    purpose: str
    label: str
    totals: TotalsOut


class CourseCostOut(BaseModel):
    course_id: int
    title: str
    # False : cours supprimé depuis (son coût reste compté).
    exists: bool
    totals: TotalsOut
    levels: list[LevelOut]
    purposes: list[PurposeOut]


class DayOut(BaseModel):
    day: str
    totals: TotalsOut


class SharedOut(BaseModel):
    username: str
    connection: str
    calls: int
    cost_usd: float


class SummaryOut(BaseModel):
    currency: Literal["USD"] = "USD"
    prices_date: str
    days: int | None
    # Date du jour (UTC) : fin du graphique par jour.
    today: str
    total: TotalsOut
    outside_courses: TotalsOut
    providers: list[ProviderOut]
    courses: list[CourseCostOut]
    purposes: list[PurposeOut]
    daily: list[DayOut]
    unpriced_models: list[str]
    # Dépensé par des amis avec les connexions que ce compte partage.
    shared: list[SharedOut]
    carbon: CarbonInfoOut = Field(default_factory=CarbonInfoOut)


def _purposes(items: dict[str, service.Totals]) -> list[PurposeOut]:
    order = list(service.PURPOSES)
    return [
        PurposeOut(purpose=p, label=service.PURPOSES.get(p, p), totals=_totals(t))
        for p, t in sorted(
            items.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else len(order)
        )
    ]


@router.get("", response_model=SummaryOut)
def read_summary(
    user: UserDep,
    session: SessionDep,
    days: Annotated[int | None, Query(ge=1, le=3660)] = None,
) -> SummaryOut:
    """Coûts du compte : total, par fournisseur et modèle, par cours et niveau, par usage."""
    s = service.summary(session, user.id, days)
    return SummaryOut(
        prices_date=prices_date(),
        days=days,
        today=datetime.now(UTC).date().isoformat(),
        total=_totals(s.total),
        outside_courses=_totals(s.outside_courses),
        providers=[
            ProviderOut(
                kind=p.kind,
                connection=p.connection,
                connection_id=p.connection_id,
                subscription=p.kind in SUBSCRIPTION_KINDS,
                totals=_totals(p.totals),
                models=[
                    ModelOut(model=m.model, totals=_totals(m.totals))
                    for m in sorted(p.models.values(), key=lambda m: -m.totals.calls)
                ],
            )
            for p in s.providers
        ],
        courses=[
            CourseCostOut(
                course_id=c.course_id,
                title=c.title,
                exists=c.exists,
                totals=_totals(c.totals),
                levels=[
                    LevelOut(
                        level_id=lv.level_id,
                        title=lv.title,
                        level=lv.level,
                        totals=_totals(lv.totals),
                    )
                    # Niveaux dans l'ordre de création ; « Tout le cours » (sans niveau) d'abord.
                    for lv in sorted(c.levels.values(), key=lambda lv: lv.level_id or 0)
                ],
                purposes=_purposes(c.purposes),
            )
            for c in s.courses
        ],
        purposes=_purposes(s.purposes),
        daily=[DayOut(day=d, totals=_totals(t)) for d, t in s.days.items()],
        unpriced_models=s.unpriced_models,
        shared=[SharedOut(**vars(line)) for line in s.shared],
    )


# Nombre de chapitres supposé pour estimer un cours en chapitres (l'IA en choisit 3 à 8).
CHAPTERS_ESTIMATE = 5


class EstimateIn(BaseModel):
    format: CourseFormatIn = "parcours"
    level: Level = "debutant"
    level_end: Level | None = None
    generate_all: bool = False
    use_papers: bool = False

    @model_validator(mode="after")
    def _check_range(self) -> "EstimateIn":
        end = self.level_end or self.level
        if LEVEL_ORDER.index(end) < LEVEL_ORDER.index(self.level):
            raise ValueError("le niveau d'arrivée doit suivre le niveau de départ")
        return self


class EstimateLineOut(BaseModel):
    role: str
    label: str
    model: str
    calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    included: bool
    co2_g: float


class EstimateOut(BaseModel):
    input_tokens: int
    output_tokens: int
    cost_usd: float
    included_usd: float
    energy_wh: float
    co2_g: float
    unpriced_models: list[str]
    lines: list[EstimateLineOut]


class EstimateResultOut(BaseModel):
    currency: Literal["USD"] = "USD"
    prices_date: str
    # Ce que la création lance tout de suite, et le cours complet.
    plan: EstimateOut
    full: EstimateOut
    # Ce que coûtera la création avec les options choisies (plan, ou tout si generate_all).
    now: EstimateOut
    levels: int
    steps_per_level: dict[str, float]
    basis: Literal["history", "mixed", "defaults"]
    carbon: CarbonInfoOut = Field(default_factory=CarbonInfoOut)


def _choice(provider: Provider) -> service.AIChoice:
    usage = provider.usage if isinstance(provider, LabeledProvider) else None
    if usage is None:
        return service.AIChoice(label_of(provider), provider.name, provider.name)
    return service.AIChoice(label_of(provider), usage.kind, usage.model)


def _estimate_out(e: service.Estimate) -> EstimateOut:
    return EstimateOut(
        input_tokens=e.input_tokens,
        output_tokens=e.output_tokens,
        cost_usd=e.cost_usd,
        included_usd=e.included_usd,
        energy_wh=e.energy_wh,
        co2_g=e.co2_g,
        unpriced_models=e.unpriced,
        lines=[
            EstimateLineOut(
                role=line.role,
                label=line.label,
                model=line.model,
                calls=round(line.calls),
                input_tokens=round(line.input_tokens),
                output_tokens=round(line.output_tokens),
                cost_usd=line.cost_usd,
                included=line.included,
                co2_g=line.co2_g,
            )
            for line in e.lines
        ],
    )


@router.post("/estimate", response_model=EstimateResultOut)
def estimate(body: EstimateIn, user: UserDep, session: SessionDep, ai: AIDep) -> EstimateResultOut:
    """Coût probable d'un cours avant sa création, avec les IA du compte."""
    end = body.level_end or body.level
    levels = LEVEL_ORDER[LEVEL_ORDER.index(body.level) : LEVEL_ORDER.index(end) + 1]
    if body.format == "cours":
        # Un seul niveau, en chapitres : chaque chapitre compte comme une étape de ce niveau.
        levels = [body.level] * CHAPTERS_ESTIMATE
    result = service.estimate(
        session,
        user.id,
        levels=levels,
        main=_choice(ai.main),
        light=_choice(ai.light) if ai.light else None,
        light_levels=ai.light_levels,
        review=_choice(ai.review) if ai.review else None,
        review_auto=ai.review_auto,
        review_scope=ai.review_scope,
        review_iterations=ai.review_iterations,
        use_papers=body.use_papers,
    )
    plan, full = _estimate_out(result.plan), _estimate_out(result.full)
    if body.format == "cours":
        # Rien ne s'écrit à l'avance dans un cours : il se révise avec l'assistant, séance
        # après séance (coût des séances à part, selon l'usage).
        full = plan
    return EstimateResultOut(
        prices_date=prices_date(),
        plan=plan,
        full=full,
        now=full if body.generate_all else plan,
        levels=result.levels,
        steps_per_level=result.steps_per_level,
        basis=result.basis,
    )


class PriceOut(BaseModel):
    model: str
    input_per_mtok: float
    output_per_mtok: float


class PricesOut(BaseModel):
    prices_date: str
    # Relevé automatique (catalog.py) ; False : tarifs intégrés, aucun relevé n'a encore réussi.
    automatic: bool
    builtin: list[PriceOut]
    custom: list[PriceOut]


class PriceIn(BaseModel):
    model: str = Field(min_length=1, max_length=200, pattern=r"^\S+$")
    input_per_mtok: float = Field(ge=0, le=10_000)
    output_per_mtok: float = Field(ge=0, le=10_000)


def _prices(session: Session, user_id: int) -> PricesOut:
    rows = session.scalars(
        select(AIPrice).where(AIPrice.user_id == user_id).order_by(AIPrice.model)
    )
    return PricesOut(
        prices_date=prices_date(),
        automatic=is_live(),
        builtin=[
            PriceOut(model=m, input_per_mtok=p.input_per_mtok, output_per_mtok=p.output_per_mtok)
            for m, p in known_prices().items()
        ],
        custom=[
            PriceOut(
                model=r.model, input_per_mtok=r.input_per_mtok, output_per_mtok=r.output_per_mtok
            )
            for r in rows
        ],
    )


MAX_CUSTOM_PRICES = 100


@router.get("/prices", response_model=PricesOut)
def read_prices(user: UserDep, session: SessionDep) -> PricesOut:
    return _prices(session, user.id)


@router.put("/prices", response_model=PricesOut)
def save_price(body: PriceIn, user: UserDep, session: SessionDep) -> PricesOut:
    """Tarif d'un modèle pour ce compte (remplace le tarif connu, ou en donne un)."""
    row = session.scalar(
        select(AIPrice).where(AIPrice.user_id == user.id, AIPrice.model == body.model)
    )
    if row is None:
        count = len(list(session.scalars(select(AIPrice.id).where(AIPrice.user_id == user.id))))
        if count >= MAX_CUSTOM_PRICES:
            raise HTTPException(
                status_code=422, detail=f"{MAX_CUSTOM_PRICES} tarifs au plus par compte."
            )
        row = AIPrice(user_id=user.id, model=body.model)
        session.add(row)
    row.input_per_mtok = body.input_per_mtok
    row.output_per_mtok = body.output_per_mtok
    session.commit()
    return _prices(session, user.id)


@router.delete("/prices", response_model=PricesOut)
def delete_price(
    user: UserDep, session: SessionDep, model: Annotated[str, Query(min_length=1, max_length=200)]
) -> PricesOut:
    row = session.scalar(select(AIPrice).where(AIPrice.user_id == user.id, AIPrice.model == model))
    if row is None:
        raise HTTPException(status_code=404, detail="Tarif introuvable")
    session.delete(row)
    session.commit()
    return _prices(session, user.id)
