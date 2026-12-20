"""Choix du fuseau horaire par ville (MEC-03).

On tape une ville, même petite (« Chicoutimi »), et on obtient son fuseau IANA avec la grande
ville qui donne la même heure dans sa région (« Montréal »). Données : GeoNames (CC BY 4.0) via
le paquet `geonamescache`, villes de plus de 15 000 habitants environ, chargées une seule fois.
"""

import unicodedata
from dataclasses import dataclass
from functools import cache

import geonamescache  # type: ignore[import-untyped]

MAX_RESULTS = 8


@dataclass(frozen=True)
class City:
    name: str
    country: str  # code ISO à deux lettres
    admin1: str
    timezone: str
    timezone_key: str  # fuseau normalisé (« europe paris »), calculé une fois
    population: int
    key: str  # nom principal, normalisé
    keys: tuple[str, ...]  # autres noms, normalisés


@dataclass(frozen=True)
class Match:
    city: str
    country: str
    timezone: str
    # Grande ville qui a la même heure (None si c'est la plus grande de son fuseau).
    reference: str | None


def normalize(text: str) -> str:
    """Minuscules, sans accents ni traits d'union : « Montréal » = « montreal »."""
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    for sep in "-'’._/":
        plain = plain.replace(sep, " ")
    return " ".join(plain.lower().split())


@cache
def _cities() -> tuple[City, ...]:
    raw = geonamescache.GeonamesCache().get_cities().values()
    cities = []
    for c in raw:
        key = normalize(c["name"])
        keys = {normalize(a) for a in c.get("alternatenames", [])} - {"", key}
        cities.append(
            City(
                name=c["name"],
                country=c["countrycode"],
                admin1=c.get("admin1code") or "",
                timezone=c["timezone"],
                timezone_key=normalize(c["timezone"]),
                population=int(c.get("population") or 0),
                key=key,
                keys=tuple(sorted(keys)),
            )
        )
    cities.sort(key=lambda c: -c.population)
    return tuple(cities)


@cache
def _references() -> tuple[dict[tuple[str, str, str], City], dict[str, City]]:
    """Plus grande ville par (fuseau, pays, région), et par fuseau seul."""
    by_region: dict[tuple[str, str, str], City] = {}
    by_zone: dict[str, City] = {}
    for c in _cities():  # déjà triées de la plus peuplée à la moins peuplée
        by_region.setdefault((c.timezone, c.country, c.admin1), c)
        by_zone.setdefault(c.timezone, c)
    return by_region, by_zone


def reference_city(city: City) -> str | None:
    by_region, by_zone = _references()
    """Plus grande ville de la région à la même heure (Chicoutimi → Montréal) ; pour cette
    ville-là, la plus grande du fuseau (Montréal → Toronto, Marseille → Paris)."""
    for ref in (by_region.get((city.timezone, city.country, city.admin1)), by_zone[city.timezone]):
        if ref is not None and ref is not city:
            return ref.name
    return None


def search(query: str, limit: int = MAX_RESULTS) -> list[Match]:
    """Villes dont le nom commence par la recherche, puis celles dont un autre nom (« Londres »)
    commence par elle, puis celles qui la contiennent ; les plus peuplées d'abord dans chaque
    groupe. Un nom de fuseau IANA (« Europe/Paris ») trouve les villes de ce fuseau."""
    q = normalize(query)
    if len(q) < 2:
        return []
    tiers: tuple[list[City], list[City], list[City]] = ([], [], [])
    for c in _cities():  # de la plus peuplée à la moins peuplée
        if c.key.startswith(q) or c.timezone_key == q:
            tiers[0].append(c)
            if len(tiers[0]) >= limit:
                break
        elif any(k.startswith(q) for k in c.keys):
            tiers[1].append(c)
        elif q in c.key or any(q in k for k in c.keys):
            tiers[2].append(c)
    found = (tiers[0] + tiers[1] + tiers[2])[:limit]
    return [Match(c.name, c.country, c.timezone, reference_city(c)) for c in found]
