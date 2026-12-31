"""Application de test de bout en bout : la vraie API, avec un faux fournisseur d'IA.

Usage (base de développement) : uv run uvicorn tests.e2e_app:app --port 8000
Ne sert qu'aux tests manuels ou automatisés de l'interface, sans clé d'IA.
"""

import asyncio
import copy
import itertools
import json
import os
import re
from collections.abc import Callable
from typing import Annotated, Any
from urllib.parse import urlencode

import httpx2
from fastapi import Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.ai import pool
from app.ai.base import AIError
from app.ai.roles import AISet, LabeledProvider
from app.ai.routes import _account_ai, get_ai, get_provider
from app.auth import external
from app.auth.routes import UserDep
from app.cards.routes import cards_provider
from app.courses.routes import ideas_provider
from app.courses.schemas import LEVEL_ORDER
from app.culture.routes import CultureAI, culture_ai
from app.db import get_session_factory
from app.documents import web
from app.exercises.routes import detect_provider
from app.images.commons import Commons
from app.main import app
from app.models import User
from app.papers import client as papers_client
from app.usage import meter
from tests.conftest import EXAM, LESSON, LEVEL_PLAN, RECAP, TEST
from tests.e2e_culture import culture_batch, culture_check, culture_help
from tests.fake_login import FakeServices

# Délai simulé de chaque réponse (s), pour voir le suivi de génération dans l'interface.
DELAY = float(os.environ.get("E2E_DELAY", "0"))


def _module(title: str, lessons: list[str], branch: str | None = None) -> dict[str, Any]:
    return {
        "title": title,
        "objectives": [f"Savoir {title.lower()}"],
        "lessons": [{"title": t, "summary": f"{t}, pas à pas."} for t in lessons],
        "branch": branch,
    }


BRANCHED_PLAN = {
    "modules": [
        _module("Les bases", ["Le courant", "La tension"]),
        {
            **_module("Électronique", ["La diode", "Le transistor"], "Électronique"),
            "difficulty": "difficile",
        },
        _module("Réseau électrique", ["Le transformateur", "Les lignes"], "Énergie"),
    ]
}


E2E_IMAGE_URL = "https://upload.wikimedia.org/e2e/1024px-rue-tram.jpg"

OPEN_ANSWER = {
    "type": "open_answer",
    "image": {"query": "tram street cafe", "alt": "Une rue avec un tram et un café"},
    "prompt": "Une photo montre une rue avec un tramway rouge, un « Café Lumière » et des "
    "ombres longues. **Que peux-tu en déduire, et comment ?**",
    "expected": [
        "Le nom du café, à chercher sur une carte",
        "Le tramway : la ville a un réseau de tram",
        "Les ombres longues : début ou fin de journée",
        "Recouper avant de conclure",
    ],
    "method": "Lister les indices, les vérifier un par un, recouper, conclure avec prudence.",
    "model_answer": "Le café se cherche sur une carte ; le tram réduit la liste des villes ; "
    "l'ombre donne le moment de la journée. On recoupe avant de conclure.",
}

COACH_GRADE = {
    "points": [
        {"index": 0, "status": "trouve", "comment": "Tu pars bien de la tension de la pile."},
        {"index": 1, "status": "partiel", "comment": "Le courant augmente, mais sans U = RI."},
        {"index": 2, "status": "manque", "comment": "La puissance reçue n'est pas citée."},
    ],
    "extra": [],
    "overanalysis": [],
    "errors": [],
    "method": "a_ameliorer",
    "method_comment": "Relie la tension au courant par la loi d'Ohm.",
    "score": 55,
    "confidence": "haute",
    "doubts": ["« Plus d'énergie » peut vouloir dire puissance : je l'ai compté manqué."],
    "summary": "Bonne intuition ; il manque le lien par U = RI et la puissance.",
}

OPEN_GRADE = {
    "points": [
        {"index": 0, "status": "trouve", "comment": "Tu cherches « Café Lumière » sur une carte."},
        {"index": 1, "status": "partiel", "comment": "Tram vu, sans en tirer de liste de villes."},
        {"index": 2, "status": "manque", "comment": "Les ombres ne sont pas exploitées."},
        {"index": 3, "status": "trouve", "comment": "Tu dis vouloir vérifier avant de conclure."},
    ],
    "extra": ["La langue de l'enseigne situe le pays."],
    "overanalysis": ["« C'est à Lyon » : plusieurs villes ont un tram rouge."],
    "errors": [],
    "method": "a_ameliorer",
    "method_comment": "Bon réflexe de vérification, mais les indices ne sont pas recoupés.",
    "score": 65,
    "confidence": "moyenne",
    "doubts": ["Je ne vois pas la photo : je me fie à la description de la consigne."],
    "summary": "Bonne observation des enseignes ; exploite aussi les ombres et recoupe.",
}


IMAGE_PICK = {
    "choice": 0,
    "reason": "Seule image nette de la rue.",
    "seen": "Un tramway rouge à gauche, l'enseigne « Café Lumière » à droite, un panneau bleu "
    "et des ombres très allongées sur la chaussée.",
    "expected": [
        "Le nom du café, à chercher sur une carte",
        "Le tramway : la ville a un réseau de tram",
        "Les ombres longues : début ou fin de journée",
        "Recouper avant de conclure",
    ],
    "method": "Lister les indices, les vérifier un par un, recouper, conclure avec prudence.",
    "model_answer": "Le café se cherche sur une carte ; le tram réduit la liste des villes ; "
    "l'ombre donne le moment de la journée. On recoupe avant de conclure.",
}


def _fake_commons(request: httpx2.Request) -> httpx2.Response:
    """Commons simulé : une rue avec un tram (l'image elle-même est servie par le test)."""
    if request.url.host == "commons.wikimedia.org":
        page = {
            "title": "File:Rue avec tram.jpg",
            "index": 1,
            "imageinfo": [
                {
                    "thumburl": E2E_IMAGE_URL,
                    "thumbwidth": 1024,
                    "thumbheight": 683,
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Rue_avec_tram.jpg",
                    "extmetadata": {
                        "Artist": {"value": "Image de test"},
                        "LicenseShortName": {"value": "CC0"},
                    },
                }
            ],
        }
        return httpx2.Response(200, json={"query": {"pages": [page]}})
    return httpx2.Response(200, content=b"\xff\xd8\xff\xe0e2e")


IMPORTANCE = {"RI": "essentiel", "courant": "important", "tension": "moyen"}


def _coach_plan(
    lessons: list[tuple[int, str, bool]], current: int | None, shaky: int | None = None
) -> list[dict[str, Any]]:
    """Plan de la partie révisée : la loi d'Ohm puis le courant d'abord ; niveau de chaque
    point d'après ce qui est déjà révisé (acquis), en cours ou raté (fragile)."""
    ordered = sorted(lessons, key=lambda t: 0 if "RI" in t[1] else 1 if "courant" in t[1] else 2)
    plan = []
    weights = ("essentiel", "important", "moyen", "secondaire")
    for i, (n, title, seen) in enumerate(ordered):
        importance = next(
            (v for k, v in IMPORTANCE.items() if k in title), weights[min(i, len(weights) - 1)]
        )
        level = (
            "rate"
            if n == shaky
            else "en_cours"
            if n == current
            else ("maitrise" if i % 2 == 0 else "acquis")
            if seen
            else "fragile"
            if i == 2
            else "a_voir"
        )
        priority = (
            "point_faible"
            if level in ("rate", "fragile")
            else "acquis"
            if level in ("acquis", "maitrise")
            else "essentiel"
            if importance == "essentiel"
            else "a_consolider"
        )
        reason = {
            "essentiel": "Tout le calcul de l'examen part de là.",
            "important": "Revient souvent dans les exercices.",
            "moyen": "Utile pour comprendre le reste.",
            "secondaire": "Tombe rarement : vérification éclair.",
        }[importance]
        if level == "rate":
            reason = "Raté juste avant : on y revient."
        plan.append(
            {
                "lesson_id": n,
                "priority": priority,
                "importance": importance,
                "level": level,
                "reason": reason,
            }
        )
    return plan


def _point_end(lessons: list[tuple[int, str, bool]]) -> dict[str, Any]:
    """Fin du point de départ : bilan durable, niveau et plan de tout le cours."""
    base: dict[str, Any] = {"remember": [], "lesson_ids": []}
    return {
        **base,
        "done": True,
        "plan": _coach_plan(lessons, None),
        "message": "**Bilan du point de départ**\n\nTu connais les bases (unités, "
        "générateur) ; la loi d'Ohm coince dès qu'il faut isoler $R$, et l'ampèremètre en "
        "série t'a piégé. Ton examen est surtout fait de calculs : chaque séance commencera "
        "par là.",
        "blocks": [],
        "suggestions": [],
        "assessment": "Niveau intermédiaire. Acquis : unités, rôle du générateur. Points "
        "faibles : isoler R dans U = RI, place de l'ampèremètre. Examen jeudi, surtout des "
        "calculs : priorité aux exercices chiffrés.",
        "level_now": "Intermédiaire : bases solides, calculs encore hésitants.",
    }


def _coach_step(prompt: str) -> dict[str, Any]:
    """Un tour de la révision avec l'assistant (ASR-*), selon le moment de la séance."""
    course_plan = prompt.split("<plan_du_cours>", 1)[-1].split("</plan_du_cours>", 1)[0]
    lessons = [
        (int(n), title, bool(seen))
        for n, title, seen in re.findall(
            r"\[L(\d+)\] ([^:]+) :[^\n]*?( · DÉJÀ RÉVISÉE)?$", course_plan, re.M
        )
    ]
    todo = [(n, title) for n, title, seen in lessons if not seen]
    now = prompt.rsplit("Maintenant : ", 1)[-1]
    point = "Phase actuelle : diagnostic" in prompt
    base: dict[str, Any] = {"done": False, "remember": [], "plan": [], "lesson_ids": []}
    if point and ("bilan" in now or "[résultats" in now):
        return _point_end(lessons)
    if "bilan" in now or not todo:
        return {
            **base,
            "done": True,
            "message": "**Bilan de la séance**\n\n- Solide : l'unité de la tension, le rôle du "
            "générateur.\n- À revoir : la loi d'Ohm quand on cherche $R$ (refais le point "
            "« U = RI »).\n\nConseil : écris ta fiche, puis relis le mini cours demain.",
            "blocks": [],
            "suggestions": ["Encore un exercice sur U = RI"],
            "level_now": "Intermédiaire : calculs justes, on hésite encore à isoler R.",
        }
    if point and "début de la séance" in now:
        return {
            **base,
            "message": "Salut ! On fait le point de départ sur tout le cours, une fois pour "
            "toutes : ce que tu sais déjà, ce qui compte pour toi, puis un petit test. Chaque "
            "séance partira de ce bilan.\n\n"
            "**Où en es-tu sur ce cours ? Et ton examen, il porte sur quoi ?**",
            "blocks": [],
            "suggestions": [
                "Je connais les bases",
                "Je bloque sur la loi d'Ohm",
                "Examen jeudi : surtout des calculs",
            ],
        }
    if point and "[résultats" not in now:
        return {
            **base,
            "message": "Merci, c'est noté : des calculs à l'examen, et la loi d'Ohm qui coince. "
            "Petit test maintenant, sans pression : deux questions pour voir où tu en es.",
            "blocks": [
                {
                    "type": "quiz",
                    "question": "Où place-t-on l'ampèremètre pour mesurer le courant ?",
                    "choices": ["En série", "En dérivation", "N'importe où"],
                    "correct_index": 0,
                    "explanation": "En série : tout le courant doit le traverser.",
                },
                {
                    "type": "open_answer",
                    "prompt": "Explique avec tes mots pourquoi une ampoule brille plus quand on "
                    "branche une pile plus forte.",
                    "expected": [
                        "La tension de la pile est plus grande",
                        "Le courant augmente (U = RI, R fixe)",
                        "Plus de puissance reçue par l'ampoule",
                    ],
                    "method": "Partir de la tension, relier au courant par la loi d'Ohm.",
                    "model_answer": "Une pile plus forte a une tension plus grande ; la "
                    "résistance de l'ampoule ne change pas, donc le courant $I = U/R$ augmente "
                    "et l'ampoule reçoit plus de puissance.",
                    "image": None,
                    "deep_work": None,
                },
            ],
            "suggestions": ["Fais le bilan maintenant"],
        }
    if point:
        return _point_end(lessons)
    if "début de la séance" in now:
        first = sorted(todo, key=lambda t: 0 if "RI" in t[1] else 1)[0]
        return {
            **base,
            "plan": _coach_plan(lessons, first[0]),
            "lesson_ids": [first[0]],
            "level_now": "Intermédiaire : bases solides, calculs encore hésitants.",
            "message": "D'après ton point de départ, on commence par **la loi d'Ohm** (c'est "
            "l'essentiel pour tes calculs), puis le courant, puis le reste. Ton plan est à "
            "droite, il bouge avec tes réponses.\n\nOn attaque : $U = R \\times I$. Bouge le "
            "curseur : plus $R$ est grand, plus il faut de tension pour le même courant.",
            "blocks": _ohm_blocks(),
            "suggestions": ["Plus vite", "Un autre exercice", "Passe à la suite"],
        }
    current = todo[0][0]
    if ": faux" in now:
        return {
            **base,
            "plan": _coach_plan(lessons, None, shaky=current),
            "level_now": "Intermédiaire : la place des appareils de mesure reste fragile.",
            "message": "Pas grave, c'est le piège classique. Pense à un compteur d'eau : il "
            "doit être **sur** le tuyau pour compter l'eau qui passe, pas à côté. "
            "L'ampèremètre, c'est pareil : *en série*.",
            "blocks": [
                {
                    "type": "fill_blank",
                    "prompt": "Pour mesurer une tension, le voltmètre se branche en ___.",
                    "answers": ["dérivation", "derivation", "parallèle"],
                    "explanation": "La tension se mesure entre deux points : en dérivation.",
                }
            ],
            "suggestions": ["Réexplique autrement", "C'est bon, continue"],
        }
    n, title = todo[0]
    return {
        **base,
        "plan": _coach_plan(lessons, n),
        "level_now": "Intermédiaire, en progrès : la loi d'Ohm est acquise.",
        "lesson_ids": [n],
        "message": f"Bien joué. On passe à **{title}** : l'essentiel en une phrase, puis une "
        "question pour vérifier.",
        "blocks": [
            {
                "type": "quiz",
                "question": "Unité de la tension ?",
                "choices": ["Le volt", "L'ampère", "L'ohm"],
                "correct_index": 0,
                "explanation": "La tension se mesure en volts (V).",
            }
        ],
        "suggestions": ["Plus vite", "Un autre exercice", "Passe à la suite"],
    }


def _ohm_blocks() -> list[dict[str, Any]]:
    return [
        {
            "type": "function_plot",
            "title": "U en fonction de I",
            "curves": [{"expr": "R*x", "label": "U = R·I"}],
            "x_min": 0,
            "x_max": 2,
            "y_min": None,
            "y_max": None,
            "params": [
                {"name": "R", "label": "R (Ω)", "min": 1, "max": 100, "step": 1, "default": 10}
            ],
            "caption": "La pente de la droite, c'est R.",
        },
        {
            "type": "numeric",
            "prompt": "20 Ω traversée par 0,5 A : quelle tension à ses bornes ?",
            "answer": 10,
            "tolerance": 0,
            "unit": "V",
            "explanation": "$U = 20 \\times 0{,}5 = 10$ V.",
        },
    ]


SHEET: dict[str, Any] = {
    "title": "Circuits électriques",
    "subtitle": "Loi d'Ohm, montages en série et en dérivation, puissance",
    "corner_left": {
        "items": [
            "La **tension** pousse, la **résistance** freine, le **courant** circule.",
            "$U = R \\times I$ relie les trois : isole l'inconnue.",
            "En série le courant est le même ; en dérivation, la tension.",
        ]
    },
    "corner_right": {
        "items": [
            "Mettre le voltmètre **en série** : il se branche en dérivation.",
            "Oublier de convertir les mA en A avant le calcul.",
            "Additionner les résistances d'un montage en dérivation.",
        ]
    },
    "sections": [
        {
            "title": "La loi d'Ohm",
            "importance": "essentiel",
            "points": [
                "Dans un conducteur ohmique, la tension est **proportionnelle** au courant.",
                "Méthode : écrire la formule, isoler l'inconnue, vérifier les unités.",
                "Pour trouver $R$ : $R = U / I$ ; pour $I$ : $I = U / R$.",
            ],
            "formulas": ["U = R \\times I"],
            "example": "$R = 20$ Ω, $I = 0{,}5$ A : $U = 20 \\times 0{,}5 = 10$ V.",
        },
        {
            "title": "Série et dérivation",
            "importance": "important",
            "points": [
                "En **série** : même courant partout, les tensions s'additionnent.",
                "En **dérivation** : même tension aux bornes, les courants s'additionnent.",
                "Résistances en série : elles s'additionnent.",
            ],
            "formulas": [
                "R_{eq} = R_1 + R_2",
                "\\frac{1}{R_{eq}} = \\frac{1}{R_1} + \\frac{1}{R_2}",
            ],
        },
        {
            "title": "Puissance électrique",
            "importance": "moyen",
            "points": [
                "La puissance dit l'énergie reçue chaque seconde, en **watts** (W).",
                "Avec la loi d'Ohm, elle s'écrit aussi avec $R$.",
            ],
            "formulas": ["P = U \\times I = R I^2"],
            "example": "Une lampe de 12 V traversée par 2 A reçoit 24 W.",
        },
        {
            "title": "Mesurer",
            "importance": "secondaire",
            "points": [
                "Voltmètre en dérivation, ampèremètre en série, ohmmètre hors circuit.",
            ],
        },
    ],
    "by_heart": [
        "$U$ en volts (V), $I$ en ampères (A), $R$ en ohms (Ω).",
        "1 mA = 0,001 A ; 1 kΩ = 1000 Ω.",
        "$U = RI$ et $P = UI$.",
    ],
    "self_check": [
        "Que vaut $I$ si $U = 6$ V et $R = 3$ Ω ?",
        "Où brancher un voltmètre ?",
        "Deux résistances de 10 Ω en série : résistance équivalente ?",
    ],
}


MINI_BLOCKS: list[dict[str, Any]] = [
    {
        "type": "text",
        "markdown": "## 1. La loi d'Ohm (l'essentiel)\n\nLa tension aux bornes d'un dipôle "
        "ohmique est proportionnelle au courant qui le traverse. **Méthode** : écris la "
        "formule, isole l'inconnue, vérifie les unités (V, A, Ω).",
    },
    {"type": "math", "latex": "U = R \\times I", "caption": "U en volts, R en ohms, I en ampères"},
    {
        "type": "function_plot",
        "title": "Caractéristique U = R × I",
        "curves": [{"expr": "R*x", "label": "U = R I"}],
        "x_min": 0,
        "x_max": 3,
        "y_min": 0,
        "y_max": 30,
        "params": [{"name": "R", "label": "R (Ω)", "min": 1, "max": 10, "step": 1, "default": 4}],
        "caption": "Plus R est grande, plus la droite monte vite.",
    },
    {
        "type": "text",
        "markdown": "## 2. Le courant\n\nDes charges qui circulent dans un circuit **fermé** ; "
        "en série, le même courant partout.\n\n## ⚠️ Ton point faible\n\nL'ampèremètre "
        "se branche **en série**, le voltmètre **en dérivation**.",
    },
]


def _mini_test() -> dict[str, Any]:
    quiz = [
        ("Unité du courant ?", ["L'ampère", "Le volt", "L'ohm"]),
        ("Le voltmètre se branche…", ["En dérivation", "En série", "Hors circuit"]),
        ("Si R double à U fixe, I…", ["Diminue de moitié", "Double aussi", "Reste le même"]),
        ("Unité de la résistance ?", ["L'ohm", "Le watt", "Le coulomb"]),
        ("En série, le courant est…", ["Le même partout", "Plus fort au début", "Nul partout"]),
    ]
    questions: list[dict[str, Any]] = [
        {
            "type": "quiz",
            "question": q,
            "choices": choices,
            "correct_index": 0,
            "explanation": choices[0] + ".",
        }
        for q, choices in quiz
    ]
    questions.insert(
        1,
        {
            "type": "numeric",
            "prompt": "U = 12 V, R = 4 Ω : I = ?",
            "answer": 3,
            "tolerance": 0,
            "unit": "A",
            "explanation": "$I = U/R = 3$ A.",
        },
    )
    questions.insert(
        4,
        {
            "type": "fill_blank",
            "prompt": "La loi d'Ohm s'écrit U = R × ___.",
            "answers": ["I"],
            "explanation": "$U = RI$.",
        },
    )
    questions.append(
        {
            "type": "numeric",
            "prompt": "R = 10 Ω, I = 0,2 A : U = ?",
            "answer": 2,
            "tolerance": 0,
            "unit": "V",
            "explanation": "$U = 10 \\times 0{,}2 = 2$ V.",
        }
    )
    return {"questions": questions}


def _exercise_reply(prompt: str) -> dict[str, Any]:
    """Assistant d'exercice : conseil, vérification avec l'outil SQL, solution sur demande."""
    asked = prompt.rsplit("Message de l'élève", 1)[-1]
    base = {"action": "answer", "full_solution": False, "asks_solution": False}
    if "[SOLUTION DEMANDÉE]" in asked.split("\n", 1)[0]:
        return {
            **base,
            "full_solution": True,
            "answer": "Voici la solution, pas à pas :\n\n```sql\n"
            "SELECT classe, AVG(note) AS moyenne\n"
            "FROM eleves\nGROUP BY classe\nHAVING AVG(note) >= 12\nORDER BY moyenne DESC;\n```\n\n"
            "1. `GROUP BY classe` fait un groupe par classe.\n2. `AVG(note)` calcule la moyenne "
            "de chaque groupe.\n3. `HAVING` filtre **après** le regroupement (un `WHERE` ne voit "
            "pas encore les moyennes).\n\n**À toi :** garde seulement les classes de plus de 2 "
            "élèves.",
        }
    if "Relis" in asked and "Outils déjà lancés" not in prompt:
        return {
            **base,
            "action": "sql",
            "answer": "",
            "sql": "SELECT classe, AVG(note) FROM eleves WHERE AVG(note) >= 12 GROUP BY classe;",
            "files": [],
        }
    if "Relis" in asked:
        return {
            **base,
            "answer": "J'ai lancé ta requête sur une base de test : SQLite répond **misuse of "
            "aggregate**. Ton `GROUP BY` est juste, mais le filtre sur la moyenne est au mauvais "
            "endroit.\n\n**Indice :** quel mot-clé filtre des *groupes* plutôt que des *lignes* ?",
        }
    if "solution" in asked.lower():
        return {
            **base,
            "asks_solution": True,
            "answer": "Je peux te la donner si tu confirmes. Avant ça : tu as déjà le "
            "`GROUP BY` ; il ne manque qu'un mot-clé. Veux-tu un dernier indice ?",
        }
    return {
        **base,
        "answer": "On y va par étapes :\n\n1. Qu'est-ce qu'on regroupe ? (indice : la colonne "
        "`classe`)\n2. Quelle fonction calcule une moyenne en SQL ?\n3. Comment ne garder "
        "que certains groupes ?\n\nÉcris une première requête et dépose-la dans **Mon "
        "travail** : je la relirai avec toi.",
    }


def _split_level(level: str, title: str, path: list[str], *notions: str) -> dict[str, Any]:
    return {
        "level": level,
        "title": title,
        "description": f"{title} : comprendre et pratiquer.",
        "notions": list(notions),
        "path": path,
    }


# Parcours qui se sépare après un tronc commun (NIV-07) : en deux chemins ; en deux, dont un se
# sépare encore plus loin ; puis pareil avec trop de chemins pour tout montrer.
_IMAGES = [
    _split_level("avance", "Diffusion", ["Images"], "bruit", "débruitage"),
    _split_level("expert", "Guidage et ControlNet", ["Images"], "CFG", "LoRA"),
]
_ATTENTION = _split_level("avance", "Attention", ["Texte"], "jeton", "attention")
_TUNING = _split_level("avance", "Affiner un modèle", ["Texte"], "réglage", "jeu de données")
SPLIT_LEVELS = {
    "chemins": [
        *_IMAGES,
        _ATTENTION,
        _split_level("expert", "Alignement et RLHF", ["Texte"], "RLHF", "DPO"),
    ],
    "fourches": [
        *_IMAGES,
        _ATTENTION,
        _TUNING,
        *(
            _split_level("expert", f"{name} en pratique", ["Texte", name], f"{name} 1", f"{name} 2")
            for name in ("Agents", "Documents")
        ),
    ],
    "arbre": [
        *_IMAGES,
        _ATTENTION,
        _TUNING,
        *(
            _split_level("expert", f"{name} en pratique", ["Texte", name], f"{name} 1", f"{name} 2")
            for name in ("Agents", "Documents", "Code", "Traduction")
        ),
        *(
            _split_level(level, f"{name} : {title}", [name], f"{name} {title}", f"{name} {level}")
            for name in ("Voix", "Vidéo", "Robots")
            for level, title in (("avance", "les modèles"), ("expert", "aller au bout"))
        ),
    ],
}


def split_outline(kind: str) -> dict[str, Any]:
    return {
        "title": "L'IA générative, des bases aux modèles",
        "description": "Un socle commun, puis la direction de ton choix.",
        "domain": "programmation",
        "discipline": "Intelligence artificielle",
        "levels": [
            _split_level("debutant", "Comment une machine apprend", [], "données", "erreur"),
            _split_level("intermediaire", "Réseaux de neurones", [], "couche", "gradient"),
            *SPLIT_LEVELS[kind],
        ],
    }


# Vraie cuvette en relief : remplace la scène 3D de la leçon, s'il y en a une.
BOWL = {
    "type": "scene3d",
    "title": "La cuvette de la perte vue d'en haut du brouillard",
    "objects": [
        {
            "shape": "sphere",
            "position": [x, f"0.3*(({x})^2+({z})^2)+0.12", z],
            "rotation": ["0", "0", "0"],
            "scale": ["0.3", "0.3", "0.3"],
            "color": color,
            "label": label,
            "opacity": 1,
        }
        for x, z, color, label in (
            ("0", "0", "#16a34a", "Fond de la vallée"),
            ("p", "q", "#dc2626", "Toi (a, b)"),
            ("p*(1-0.6*s)", "q*(1-0.6*s)", "#f97316", "Après un pas"),
        )
    ],
    "surfaces": [
        {
            "expr": "0.3*(x^2+z^2)",
            "x_min": -3,
            "x_max": 3,
            "z_min": -3,
            "z_max": 3,
            "color_low": "#22c55e",
            "color_high": "#ef4444",
            "label": "Perte (hauteur)",
            "opacity": 1,
        }
    ],
    "params": [
        {"name": "p", "label": "Bouton a", "min": -2.5, "max": 2.5, "step": 0.1, "default": 1.8},
        {"name": "q", "label": "Bouton b", "min": -2.5, "max": 2.5, "step": 0.1, "default": -1.2},
        {"name": "s", "label": "Longueur du pas", "min": 0, "max": 1, "step": 0.1, "default": 0.3},
    ],
    "animate": False,
    "camera": [4, 5, 6],
    "caption": "La hauteur de la surface, c'est la perte : change a et b pour te déplacer.",
}


def _lesson_edit(prompt: str) -> dict[str, Any]:
    scene = re.search(r'^\[(\d+)\] {"type": "scene3d"', prompt, re.M)
    if scene:
        change = {"action": "replace", "block": int(scene[1]), "content": BOWL}
        summary = "la cuvette de la perte est maintenant une vraie surface en relief, sans texte "
        return {"changes": [change], "summary": summary + "qui la cache."}
    text = {"type": "text", "markdown": "Le symbole de l'ohm est **Ω**."}
    return {
        "changes": [{"action": "insert_after", "block": 2, "content": text}],
        "summary": "le symbole Ω est précisé juste après le graphique de la loi d'Ohm.",
    }


class ScriptedProvider:
    name = "e2e"
    vision = True

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Any
    ) -> Any:
        return await self.complete_json(system, prompt, schema)

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        result = await self._answer(system, prompt, schema)
        # Jetons approximatifs (4 caractères par jeton), pour remplir la page Coûts.
        meter.report(len(system + prompt) // 4, len(json.dumps(result)) // 4)
        return result

    async def _answer(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        await asyncio.sleep(DELAY)
        properties = schema.get("properties", {})
        if "ready" in properties and "<cours_actuel>" in prompt:  # régénération : l'élève commence
            return {
                "reply": "D'accord : je mets plus de projets dès le premier niveau, et je garde "
                "la partie qui te plaît.",
                "choices": [],
                "ready": True,
                "brief": "- Un projet par niveau\n- Moins de théorie\n- Garder les bases",
            }
        if "ready" in properties:  # discussion de cadrage : deux questions puis le résumé
            asked = prompt.count("\nToi : ")
            if asked >= 2 or "Termine maintenant" in prompt:
                return {
                    "reply": "Voici ce que je retiens.",
                    "choices": [],
                    "ready": True,
                    "brief": "- Objectif : réparer ses montages\n- Privilégier la pratique",
                }
            question = ["Pourquoi veux-tu apprendre ce sujet ?", "Que sais-tu déjà ?"][asked]
            choices = [["Un projet", "Un examen"], ["Rien", "Les bases"]][asked]
            return {"reply": question, "choices": choices, "ready": False}
        if "assistant d'exercices de Cursus" in system:  # aide aux exercices (EXE-02)
            return _exercise_reply(prompt)
        if "Tu classes un exercice de Cursus" in system:  # chapitre détecté (EXE-09)
            return {"chapter": 1}
        if "Tu ranges de nouveaux documents" in system:  # document ajouté à un cours (SHR-04)
            return {
                "new_sections": [
                    {
                        "chapter": 1,
                        "section": {
                            "title": "Exercices types des annales",
                            "objectives": ["Refaire les exercices qui tombent souvent"],
                            "lessons": [
                                {"title": "Le calcul guidé", "summary": "La méthode pas à pas."}
                            ],
                        },
                    }
                ],
                "note": "Les annales ajoutent des exercices types au premier chapitre.",
            }
        if "fiche de révision d'un élève" in system:  # fiche de la séance (ASR-07)
            if "<demande>" not in prompt:
                return SHEET
            added = {
                "title": "Exemple chiffré",
                "importance": "moyen",
                "points": ["20 Ω et 0,5 A : $U = 10$ V."],
            }
            return {**SHEET, "sections": [*SHEET["sections"], added]}
        if "mini cours de révision" in system:  # mini cours de la séance (ASR-12)
            return {
                "title": "Circuits électriques en 5 minutes",
                "blocks": MINI_BLOCKS,
                **{"test": _mini_test()["questions"]},
            }
        if "lesson_ids" in properties and "done" in properties:  # révision avec l'assistant
            return _coach_step(prompt)
        if "issues" in properties:  # relecture d'une leçon
            return {
                "verdict": "a_ameliorer",
                "summary": "Leçon claire ; le quiz final peut être plus exigeant.",
                "issues": [
                    {
                        "severity": "moyen",
                        "block": 3,
                        "problem": "Les distracteurs du quiz sont trop faciles.",
                        "fix": "Proposer « Watt » et « Coulomb ».",
                    }
                ],
                "suggestions": ["Ouvrir sur une ampoule qui grille : pourquoi ?"],
                "exercise_ideas": [
                    {
                        "title": "Le circuit mystère",
                        "description": "Retrouver la résistance cachée à partir de mesures.",
                        "block_type": "sandbox",
                    }
                ],
            }
        if "allowed" in properties:  # vérification avant publication
            personal = "tante" in prompt.lower()
            reason = "Ce cours porte sur une personne privée." if personal else "Sujet général."
            return {"allowed": not personal, "reason": reason}
        if "query" in properties:  # requête de papiers
            return {"query": "electric circuits"}
        if "classes les sources" in system:  # classement des sources du cours (SRC-02)
            return {
                "picks": [
                    {"number": 1, "tier": "essentielle", "reason": "Le cœur du cours."},
                    {"number": 2, "tier": "essentielle", "reason": "La base théorique."},
                    {"number": 6, "tier": "pepite", "reason": "Une histoire étonnante."},
                ]
            }
        if "picks" in properties and " — " in prompt:  # lectures d'une leçon : d'autres papiers
            first = 3 + len(prompt) % 3  # varie d'une leçon à l'autre
            return {
                "picks": [
                    {"number": n, "reason": f"Lecture complémentaire {n}."}
                    for n in range(first, first + 3)
                ]
            }
        if "picks" in properties:  # choix de papiers
            return {
                "picks": [
                    {"number": 2, "reason": "Une synthèse claire."},
                    {"number": 1, "reason": "Le papier fondateur."},
                ]
            }
        if "keep" in properties:  # réorientation : garder la première partie écrite (CAD-04)
            return {"keep": [1], "reason": "Les bases servent toujours."}
        if "cards" in properties:  # cartes de mémorisation (M10)
            count = prompt.count("<lecon numero=")
            return {
                "cards": [
                    card
                    for n in range(1, count + 1)
                    for card in (
                        {
                            "lesson": n,
                            "front": f"Unité du courant électrique ? (leçon {n})",
                            "back": "L'ampère (A)",
                            "hint": "Un physicien français",
                        },
                        {"lesson": n, "front": f"Loi d'Ohm ? (leçon {n})", "back": "$U = R I$"},
                        {
                            "lesson": n,
                            "front": f"Que mesure un voltmètre ? (leçon {n})",
                            "back": "Une tension, en volts",
                        },
                    )
                ]
            }
        if "chapters" in properties:  # cours en chapitres (CRS-06)
            return {
                "title": "La théorie des couleurs",
                "description": "Comprendre comment les couleurs se mélangent et s'accordent.",
                # Niveau choisi par l'IA (EXA-07) ; ignoré si l'élève en a imposé un.
                "level": "avance",
                "domain": "arts",
                "discipline": "Peinture",
                "chapters": [
                    {
                        "title": t,
                        "description": f"{t}, en pratique.",
                        "notions": [f"{t} : base", f"{t} : usage"],
                        "part": part,
                    }
                    for t, part in (
                        ("Le cercle chromatique", "bases"),
                        ("Les contrastes", "coeur"),
                        ("Les harmonies", "coeur"),
                        ("La couleur en peinture", "approfondi"),
                    )
                ],
                "further": [
                    {"title": t, "description": f"{t}, hors du cours.", "notions": [t, f"{t} 2"]}
                    for t in ("La vision des couleurs", "Les couleurs à l'écran")
                ],
            }
        if "essentials" in properties:  # chapitre de cours : essentiel puis détails (EXA-07)
            return {
                "essentials": [
                    _module("Les idées clés", ["Ce qu'il faut savoir", "La méthode à connaître"])
                ],
                "details": [
                    _module("Les cas particuliers", ["Les exceptions utiles"]),
                    _module("Pour bien nuancer", ["Les pièges de l'examen"]),
                ],
            }
        if "notions" in properties and "<souhait>" in prompt:  # nouveau chapitre
            wish = prompt.split("<souhait>\n", 1)[1].split("\n", 1)[0]
            return {
                "title": wish[:1].upper() + wish[1:],
                "description": "Le chapitre demandé.",
                "notions": [f"{wish} : base", f"{wish} : usage"],
                "part": "approfondi",
            }
        if "related" in properties:  # nom et place d'un sujet (CUL-15, CUL-18)
            typed = prompt.split("<sujet_demande>")[1].split("</sujet_demande>")[0]
            listed = [line for line in prompt.splitlines() if line[:1].isdigit()]
            name = {"les volcant": "Les volcans", "starwars": "Star Wars"}.get(typed, typed)
            film = any(w in typed.lower() for w in ("star", "espoir", "empire", "alien"))
            saga = [n for n, line in enumerate(listed, 1) if "Star Wars" in line]
            inside = "espoir" in typed.lower() or "empire" in typed.lower()
            return {
                "name": name[:1].upper() + name[1:],
                "theme": "ecrans" if film else "nature",
                "parent": saga[0] if saga and inside else 0,
                "moves": [
                    {"number": n, "theme": "nature"}
                    for n, line in enumerate(listed, 1)
                    if "à ranger" in line
                ],
                "related": [],
                "keywords": [],
            }
        if "merges" in properties:  # « Vérifier l'organisation » (ADM-09)
            listed = [line for line in prompt.splitlines() if line[:1].isdigit()]
            aliens = [n for n, line in enumerate(listed, 1) if "Alien" in line]
            volcanoes = [n for n, line in enumerate(listed, 1) if "olcan" in line]
            return {
                "groups": [{"name": "La science-fiction", "theme": "ecrans"}],
                "moves": [{"number": n, "theme": "ecrans", "parent": -1} for n in aliens],
                "renames": [{"number": n, "name": "Les volcans du monde"} for n in volcanoes[:1]],
            }
        if "fitting" in properties:  # questions reprises : les 5 premières
            return {"fitting": [1, 2, 3, 4, 5]}
        if "texts" in properties:  # fautes d'une question écrite à la main (CUL-26)
            return {"texts": re.findall(r"<texte>(.*?)</texte>", prompt)}
        if "<enonce>" in prompt:  # question à compléter (CUL-26)
            return culture_help(prompt)
        if "refused" in properties:  # questions de culture générale (CUL-01)
            level = re.search(r"toutes de difficulté (\d)", prompt)
            return culture_batch("<sujet>" in prompt, int(level[1]) if level else None)
        if "verdicts" in properties:  # vérification des questions (CUL-10)
            return culture_check(prompt)
        if "tagged" in properties:  # tags des anciennes questions (CUL-30) : mots de l'énoncé
            lines = [line for line in prompt.splitlines() if line[:1].isdigit()]
            return {
                "tagged": [
                    {"number": n, "tags": re.findall(r"[^\W\d]{6,}", line)[:3]}
                    for n, line in enumerate(lines, 1)
                ]
            }
        if "pairs" in properties:  # questions en double (CUL-27, CUL-31) : « lent » en commun
            slow = [int(x.split(".")[0]) for x in prompt.splitlines() if re.match(r"\d.*\blent", x)]
            return {
                "pairs": [
                    # La première paire est sûre, les autres à décider.
                    {"number": n, "same_as": slow[0], "identical": True, "confidence": c}
                    for n, c in zip(slow[1:], [96, 72, 55, 40, 30], strict=False)
                ]
            }
        if "domain_ideas" in properties:  # idées d'un domaine de la carte (CRS-13)
            return {
                "domain_ideas": [
                    {"topic": "Les fractales", "reason": "Des formes infinies."},
                    {"topic": "La relativité restreinte", "reason": "Temps et vitesse."},
                    {"topic": "Les volcans", "reason": "La Terre qui bouge."},
                    {"topic": "Les probabilités avec des dés", "reason": "Le hasard."},
                ]
            }
        if "ideas" in properties:  # idées de sujets d'après les cours (CRS-07)
            return {
                "ideas": [
                    {
                        "topic": "Les circuits RC",
                        "kind": "proche",
                        "reason": "La suite de tes circuits.",
                    },
                    {"topic": "L'électromagnétisme", "kind": "proche", "reason": "Même domaine."},
                    {
                        "topic": "L'électronique avec Arduino",
                        "kind": "a_cote",
                        "reason": "La pratique.",
                    },
                    {
                        "topic": "L'histoire de la photographie",
                        "kind": "loin",
                        "reason": "Pour changer d'air.",
                    },
                ]
            }
        if "levels" in properties:  # découpage en niveaux : une étape par niveau demandé
            found = re.search(r"de « (\w+) » à « (\w+) »", prompt)
            start, end = found.groups() if found else ("debutant", "debutant")
            levels = LEVEL_ORDER[LEVEL_ORDER.index(start) : LEVEL_ORDER.index(end) + 1]
            # Sujet qui contient « chemins », « fourches » ou « arbre » : NIV-07.
            if split := re.search(r"Sujet : [^\n]*(chemins|fourches|arbre)", prompt):
                return split_outline(split[1])
            return {
                "title": "Les circuits électriques",
                "description": "Comprendre tension, courant et résistance.",
                "domain": "sciences",
                "discipline": "Physique",
                "levels": [
                    {
                        "level": lv,
                        "title": f"Circuits, niveau {lv}",
                        "description": f"Ce qu'il faut savoir au niveau {lv}.",
                        "notions": ["courant", "tension", "loi d'Ohm"],
                    }
                    for lv in levels
                ],
            }
        if "modules" in properties:
            # Sujet qui contient « branche » : tronc commun puis deux spécialisations.
            if re.search(r"Sujet : [^\n]*branche", prompt):
                return BRANCHED_PLAN
            # Parcours régénéré : modules du même nom que des parties déjà faites (CAD-08).
            done = dict(
                re.findall(r"^(\d+)\. « ([^»]+) » : ", prompt.split("<deja_fait>")[-1], re.M)
            )
            numbers = (
                {title: int(n) for n, title in done.items()} if "<deja_fait>" in prompt else {}
            )
            return {
                "modules": [
                    {**m, "like_old": [numbers[m["title"]]] if m["title"] in numbers else []}
                    for m in LEVEL_PLAN["modules"]
                ]
            }
        if "changes" in properties:  # suggestion acceptée appliquée à la leçon (PRF-08)
            return _lesson_edit(prompt)
        if "verdict" in properties:  # relecture d'une suggestion
            wrong = "ampère" in prompt.lower()
            return {
                "verdict": "rejected" if wrong else "accepted",
                "domain": "électricité",
                "reason": "La tension se mesure en volts." if wrong else "Bonne remarque, merci !",
                "note": "" if wrong else "Préciser le symbole Ω de l'ohm.",
                "general": True,
            }
        if "choice" in properties:  # choix et analyse d'une vraie image (EXO-02)
            return IMAGE_PICK
        if "overanalysis" in properties and "ampoule" in prompt:  # question de la séance
            return COACH_GRADE
        if "overanalysis" in properties:  # correction d'une réponse ouverte (EXO-01)
            return OPEN_GRADE
        if "remember" in properties:  # assistant global
            return {
                "answer": "**Bilan** : tu as commencé les circuits électriques. Continue !",
                "remember": [{"kind": "preference", "text": "Aime les bilans courts"}],
            }
        if "blocks" in properties:
            if "résumé express" in prompt:
                return RECAP
            if "examen de ce niveau" in prompt:
                return EXAM
            if "test de fin de module" in prompt:
                return TEST
            if "version adaptée" in prompt:  # leçon adaptée : texte d'accueil changé
                blocks: list[dict[str, Any]] = copy.deepcopy(LESSON["blocks"])  # type: ignore[arg-type]
                blocks[0]["markdown"] = "Version adaptée : imagine un tuyau d'eau…"
                return {"blocks": blocks}
            if "[P1]" in prompt:  # cours appuyé sur des papiers : la leçon en cite un
                return {
                    "blocks": [
                        *LESSON["blocks"],
                        {"type": "text", "markdown": "D'après [P1], le courant…"},
                    ]
                }
            if "« La tension »" in prompt:  # leçon avec une question ouverte (EXO-01)
                photo = {
                    "type": "image",
                    "image": {"query": "tram street", "alt": "Une rue avec un tram"},
                    "caption": "Regarde les enseignes, les véhicules et les ombres.",
                }
                return {"blocks": [*LESSON["blocks"], photo, OPEN_ANSWER]}
            return LESSON
        cited = [1] if "[S1]" in prompt else []
        wants_papers = "papier" in prompt.lower().rsplit("question :", 1)[-1]
        return {
            "answer": "Réponse du tuteur de test" + (" (voir [S1])." if cited else "."),
            "used_sources": cited,
            "paper_query": "electric circuits" if wants_papers else None,
        }


def _papers(request: httpx2.Request) -> httpx2.Response:
    """Semantic Scholar simulé : trois vrais-faux papiers, sans réseau."""
    data = [
        {
            "paperId": f"e2e-{n}",
            "title": title,
            "authors": [{"name": "Ada Lovelace"}, {"name": "Alan Turing"}],
            "year": 2018 + n,
            "abstract": f"Abstract of {title}.",
            "externalIds": {"DOI": f"10.5555/e2e.{n}"},
            "url": f"https://www.semanticscholar.org/paper/e2e-{n}",
            "openAccessPdf": {"url": f"https://example.org/e2e-{n}.pdf"},
            "citationCount": 100 * n,
            "venue": "Physics Today",
            "publicationTypes": ["Review"] if n == 2 else ["JournalArticle"],
        }
        for n, title in enumerate(
            [
                "Ohm's law revisited",
                "A review of circuit theory",
                "Kirchhoff in practice",
                "Thevenin equivalents for students",
                "Measuring current with cheap sensors",
                "How Ohm was ignored for twenty years",
                "Circuits in the human body",
            ],
            1,
        )
    ]
    return httpx2.Response(200, json={"data": data})


papers_client.client_factory = lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(_papers))


# Pages web : toute adresse https publique renvoie la même page d'exemple (DOC-07).
_WEB_PAGE = (
    "<html><head><title>La loi d'Ohm — exemple</title></head><body><nav>Menu</nav><article>"
    "<h1>La loi d'Ohm</h1>"
    + "<p>La tension U aux bornes d'une résistance R parcourue par un courant I vaut U = RI.</p>"
    * 6
    + "</article></body></html>"
)


async def _resolve(url: str) -> str:
    return "93.184.216.34"


web.resolve_public = _resolve
_visits = itertools.count()


def _page(request: httpx2.Request) -> httpx2.Response:
    """La page d'exemple ; une adresse qui contient « changeante » est réécrite à chaque visite."""
    html = _WEB_PAGE
    if "changeante" in request.url.path:
        visit = next(_visits)
        words = " ".join(f"mot{visit}n{i}" for i in range(80))
        html = (
            f"<html><head><title>Page changeante</title></head><body><p>{words}</p></body></html>"
        )
    headers = {"content-type": "text/html; charset=utf-8"}
    return httpx2.Response(200, stream=httpx2.ByteStream(html.encode()), headers=headers)


web.Fetcher.transport = httpx2.MockTransport(_page)


FactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]


def _scripted(
    user: UserDep, factory: Callable[[], Session], model: str, connection: str
) -> LabeledProvider:
    """IA scriptée qui enregistre son usage comme une vraie (page Coûts), au tarif de Gemini."""
    usage = meter.Meter(factory, user.id, "gemini", connection, model)
    return LabeledProvider(ScriptedProvider(), f"{connection} · {model}", usage)


def _provider(user: UserDep, factory: FactoryDep) -> LabeledProvider:
    return _scripted(user, factory, "gemini-3.5-flash", "IA de test")


def _ai(user: UserDep, factory: FactoryDep) -> AISet:
    # IA de revue scriptée, relecture à la demande (bouton « Faire relire »).
    return AISet(
        main=_scripted(user, factory, "gemini-3.5-flash", "IA de test"),
        review=_scripted(user, factory, "gemini-3.1-flash-lite", "Relecture de test"),
        review_auto=False,
    )


app.dependency_overrides[get_provider] = _provider
app.dependency_overrides[get_ai] = _ai
app.dependency_overrides[_account_ai] = _ai
app.dependency_overrides[ideas_provider] = _provider
app.dependency_overrides[detect_provider] = _provider


def _culture(user: UserDep, factory: FactoryDep) -> CultureAI:
    return CultureAI(_provider(user, factory), None)


app.dependency_overrides[culture_ai] = _culture


def _pool_ai(
    _session: Session,
    user: User,
    connections: dict[int, Any],
    _labels: dict[int, str],
    factory: Callable[[], Session],
) -> AISet:
    """IA scriptée d'un joueur de salon participatif, s'il a une connexion utilisable."""
    if not connections:
        raise AIError("Aucune IA")
    return AISet(_scripted(user, factory, "gemini-3.5-flash", "IA de test"))


setattr(pool, "build_set", _pool_ai)  # noqa: B010
app.dependency_overrides[cards_provider] = _provider
# E2E_REAL_COMMONS=1 : vraie recherche sur Wikimedia Commons (réseau requis).
if not os.environ.get("E2E_REAL_COMMONS"):
    Commons.transport = httpx2.MockTransport(_fake_commons)

# Faux Google, GitHub et Discord (identifiants dans tests/fake_login.py). La page du service,
# elle, est hors du site : le navigateur de test y remplace l'adresse par /e2e/accord.
services = FakeServices()
external.transport = services.transport()


@app.get("/e2e/accord/{kind}")
def accept_login(kind: external.Kind, request: Request, e2e_email: str) -> RedirectResponse:
    """La personne accepte chez le service."""
    services.person = {"id": str(abs(hash(e2e_email))), "email": e2e_email, "verified": True}
    code, state = services.accept(str(request.url))
    back = f"{request.query_params['redirect_uri']}?{urlencode({'code': code, 'state': state})}"
    return RedirectResponse(back)
