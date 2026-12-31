"""Questions de culture générale de l'IA scriptée (tests de l'interface).

De vrais faits, simples et vérifiés, pour que les captures restent justes.
"""

import itertools
from typing import Any


def _vf(theme: str, d: int, q: str, true: bool, why: str, topic: str) -> dict[str, Any]:
    return {
        "theme": theme,
        "difficulty": d,
        "kind": "vrai_faux",
        "question": q,
        "choices": ["Vrai", "Faux"],
        "correct_index": 0 if true else 1,
        "explanation": why,
        "topic": topic,
    }


def _qcm(
    theme: str, d: int, q: str, choices: list[str], good: int, why: str, topic: str
) -> dict[str, Any]:
    return {
        "theme": theme,
        "difficulty": d,
        "kind": "qcm",
        "question": q,
        "choices": choices,
        "correct_index": good,
        "explanation": why,
        "topic": topic,
    }


POOL: list[dict[str, Any]] = [
    _vf(
        "nature",
        1,
        "Le poulpe a trois cœurs.",
        True,
        "Deux cœurs envoient le sang vers les branchies, le troisième vers le reste du corps. "
        "Son sang est bleu : il transporte l'oxygène grâce à l'hémocyanine, à base de cuivre.",
        "La biologie des céphalopodes",
    ),
    _qcm(
        "geographie",
        1,
        "Quelle est la capitale de l'Australie ?",
        ["Sydney", "Melbourne", "Canberra", "Perth"],
        2,
        "Canberra a été construite pour départager Sydney et Melbourne, rivales pour le titre. "
        "Le Parlement s'y est installé en 1927.",
        "L'histoire de l'Australie",
    ),
    _qcm(
        "histoire",
        1,
        "Pour quel événement la tour Eiffel a-t-elle été construite ?",
        [
            "Le couronnement de Napoléon III",
            "L'Exposition universelle de 1889",
            "Les Jeux olympiques de 1900",
            "La fin de la Première Guerre mondiale",
        ],
        1,
        "Elle célébrait aussi le centenaire de la Révolution. Elle devait être démontée "
        "au bout de 20 ans : son rôle d'antenne radio l'a sauvée.",
        "La tour Eiffel",
    ),
    _qcm(
        "sciences",
        1,
        "Quelle planète est la plus proche du Soleil ?",
        ["Vénus", "Mercure", "Mars", "La Terre"],
        1,
        "Mercure tourne autour du Soleil en 88 jours seulement. Pourtant la planète la plus chaude "
        "est Vénus, à cause de son épaisse atmosphère de CO₂.",
        "Le système solaire",
    ),
    _vf(
        "langue",
        2,
        "Le mot « chandail » vient des marchands d'ail des Halles de Paris.",
        True,
        "Les vendeurs d'ail (les « marchands d'ail ») portaient ce tricot, d'où « chand d'ail » "
        "puis « chandail ».",
        "L'étymologie des mots français",
    ),
    _qcm(
        "arts",
        2,
        "Qui a peint « La Jeune Fille à la perle » ?",
        ["Rembrandt", "Vermeer", "Van Gogh", "Rubens"],
        1,
        "Johannes Vermeer l'a peinte vers 1665 à Delft. On ne connaît pas l'identité du modèle ; "
        "le tableau est au Mauritshuis, à La Haye.",
        "La peinture hollandaise du Siècle d'or",
    ),
    _qcm(
        "sport",
        2,
        "Combien mesure un marathon ?",
        ["40 km", "41,5 km", "42,195 km", "45 km"],
        2,
        "La distance a été fixée en 1921, d'après le parcours des Jeux de Londres de 1908, "
        "allongé pour partir du château de Windsor.",
        "L'histoire des Jeux olympiques",
    ),
    _qcm(
        "musique",
        2,
        "Combien de touches compte un piano moderne standard ?",
        ["76", "85", "88", "92"],
        2,
        "52 blanches et 36 noires, soit plus de sept octaves. Ce nombre s'est imposé à la fin du "
        "XIXe siècle.",
        "Le fonctionnement du piano",
    ),
    _vf(
        "histoire",
        2,
        "Napoléon Bonaparte était particulièrement petit pour son époque.",
        False,
        "Il mesurait environ 1,69 m, dans la moyenne. La légende vient de la différence entre "
        "pouces français et anglais, et des caricatures britanniques.",
        "Napoléon Ier",
    ),
    _qcm(
        "ecrans",
        2,
        "Quel film d'animation a été le premier long métrage entièrement en images de synthèse ?",
        ["Shrek", "Toy Story", "Le Roi lion", "Fourmiz"],
        1,
        "Toy Story, de Pixar, est sorti en 1995. Il a fallu environ 800 000 heures de calcul "
        "pour en produire les images.",
        "L'histoire du cinéma d'animation",
    ),
    _vf(
        "sciences",
        3,
        "Le diamant et le graphite sont faits du même élément chimique.",
        True,
        "Tous deux sont du carbone pur ; seule la façon dont les atomes sont liés change. "
        "C'est pourquoi l'un est le minéral naturel le plus dur et l'autre se casse dans "
        "un crayon.",
        "Les formes du carbone",
    ),
    _qcm(
        "societe",
        3,
        "Dans quel pays est née la Croix-Rouge ?",
        ["France", "Suisse", "Belgique", "Italie"],
        1,
        "Henry Dunant l'a fondée à Genève en 1863, après avoir vu les blessés de la bataille de "
        "Solférino. Son drapeau inverse les couleurs du drapeau suisse.",
        "Le droit humanitaire",
    ),
]

# En plus, pour un lot d'une seule difficulté (CUL-24).
EXTRA: list[dict[str, Any]] = [
    _qcm(
        "sciences",
        3,
        "Quel élément chimique a pour symbole W ?",
        ["Le tungstène", "Le vanadium", "Le zirconium", "L'yttrium"],
        0,
        "W vient de « wolfram », son nom allemand. C'est le métal qui fond à la plus haute "
        "température, d'où son usage dans les filaments d'ampoules.",
        "Les noms des éléments chimiques",
    ),
    _qcm(
        "histoire",
        3,
        "Quel traité a mis fin à la guerre de Trente Ans ?",
        ["Utrecht", "Westphalie", "Verdun", "Tordesillas"],
        1,
        "Les traités de Westphalie ont été signés en 1648 à Münster et à Osnabrück. Ils ont aussi "
        "reconnu l'indépendance des Provinces-Unies.",
        "La guerre de Trente Ans",
    ),
    _qcm(
        "geographie",
        3,
        "Quelle est la capitale du Kirghizistan ?",
        ["Douchanbé", "Tachkent", "Astana", "Bichkek"],
        3,
        "Bichkek s'est appelée Frounzé de 1926 à 1991, du nom d'un chef de l'Armée rouge né "
        "dans la ville.",
        "Les pays d'Asie centrale",
    ),
    _qcm(
        "musique",
        3,
        "Qui a composé l'opéra « Didon et Énée » ?",
        ["Haendel", "Monteverdi", "Purcell", "Rameau"],
        2,
        "Henry Purcell l'a écrit vers 1689. L'air final de Didon repose sur une basse qui se "
        "répète et descend.",
        "L'opéra baroque",
    ),
]

# Questions qu'un rédacteur écrit à la main dans les tests de l'interface (CUL-26).
HAND: list[dict[str, Any]] = [
    _qcm(
        "sciences",
        2,
        "Quel métal est liquide à 20 °C ?",
        ["Le plomb", "Le mercure", "L'étain", "Le zinc"],
        1,
        "Le mercure fond à -39 °C : il est donc liquide à température ambiante. C'est pour cela "
        "qu'il a longtemps servi dans les thermomètres.",
        "Les états de la matière",
    ),
]


def culture_help(prompt: str) -> dict[str, Any]:
    """Question complétée : celle de la liste ci-dessus qui a cet énoncé."""
    asked = prompt.split("<enonce>")[1].split("</enonce>")[0]
    return {"questions": [next((q for q in HAND if q["question"] == asked), HAND[0])]}


_starts = itertools.count()


def culture_batch(subject: bool, level: int | None = None) -> dict[str, Any]:
    """Lot de 12 questions : la liste ci-dessus, avec un numéro qui les rend uniques après le
    premier lot (la banque écarte les doublons). `level` : 12 questions de cette difficulté."""
    n = next(_starts)
    out = []
    asked = POOL
    if level is not None:
        asked = [q for q in POOL + EXTRA if q["difficulty"] == level and q["kind"] == "qcm"]
    for i in range(len(POOL)):
        item = dict(asked[i % len(asked)])
        series = [str(n + 1)] if n else []
        if i >= len(asked):
            series.append(str(i // len(asked) + 1))
        if series:
            item["question"] += f" (série {'-'.join(series)})"
        if subject:
            item["theme"] = "nature"
        out.append(item)
    return {"refused": "", "questions": out}


def culture_check(prompt: str) -> dict[str, Any]:
    """Vérification des questions (CUL-10) : la bonne réponse de la liste ci-dessus, retrouvée
    par le texte de la question (qui peut porter « (série n) »)."""
    verdicts = []
    for line in prompt.splitlines():
        head, _, text = line.partition(". ")
        if not head.isdigit():
            continue
        found = next((q for q in POOL + EXTRA + HAND if text.startswith(q["question"])), None)
        right = found["correct_index"] if found else -1
        verdicts.append(
            {
                "number": int(head),
                "answer": right,
                "explained": right,
                "clear": True,
                "highlight": "",
                "keep": found is not None,
            }
        )
    return {"verdicts": verdicts}
