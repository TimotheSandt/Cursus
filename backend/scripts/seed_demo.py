"""Ajoute un cours de démonstration écrit à la main (sans IA) pour essayer le lecteur de leçons.

Usage : uv run python -m scripts.seed_demo e-mail@du.compte
Le cours est ajouté au compte indiqué (qui doit déjà exister).
La première leçon contient un exemple de chaque type de bloc. Les autres leçons seront
générées par l'IA à l'ouverture, comme pour n'importe quel cours.
"""

import sys

from sqlalchemy import select

from app.auth.service import normalize_email
from app.courses.blocks import LessonContent
from app.db import get_sessionmaker
from app.models import Course, CourseLevel, Lesson, Module, User

DEMO_BLOCKS = LessonContent.model_validate(
    {
        "blocks": [
            {
                "type": "text",
                "markdown": "Pourquoi une ampoule brille-t-elle **plus fort** avec deux piles ? "
                "Tout tient dans une relation très simple entre trois grandeurs.",
            },
            {"type": "math", "latex": "U = R \\times I", "caption": "La loi d'Ohm"},
            {
                "type": "text",
                "markdown": "$U$ est la tension (en volts), $R$ la résistance (en ohms) et $I$ "
                "l'intensité du courant (en ampères).",
            },
            {
                "type": "function_plot",
                "title": "Tension en fonction de l'intensité",
                "curves": [{"expr": "R * x", "label": "U = R·I"}],
                "x_min": 0,
                "x_max": 2,
                "y_min": 0,
                "y_max": 200,
                "params": [
                    {
                        "name": "R",
                        "label": "Résistance (Ω)",
                        "min": 10,
                        "max": 100,
                        "step": 5,
                        "default": 50,
                    }
                ],
                "caption": "Augmente R : la droite se redresse. À courant égal, il faut plus "
                "de tension.",
            },
            {
                "type": "quiz",
                "question": "Si on double la résistance à tension constante, l'intensité…",
                "choices": [
                    "double aussi",
                    "est divisée par deux",
                    "est multipliée par quatre",
                    "reste la même",
                ],
                "correct_index": 1,
                "explanation": "$I = U / R$ : si $R$ double, $I$ est divisé par deux.",
            },
            {
                "type": "numeric",
                "prompt": "Une résistance de 20 Ω est traversée par 0,5 A. Quelle est la tension ?",
                "answer": 10,
                "tolerance": 0,
                "unit": "V",
                "explanation": "$U = 20 \\times 0{,}5 = 10$ V.",
            },
            {
                "type": "fill_blank",
                "prompt": "L'unité de la résistance électrique est l'___.",
                "answers": ["ohm", "ohms"],
                "explanation": "Le nom vient du physicien Georg Ohm.",
            },
            {
                "type": "diagram",
                "mermaid": (
                    "flowchart LR\n  P[Pile] -->|courant I| R[Résistance] --> A[Ampoule] --> P"
                ),
                "caption": "Un circuit en série : le même courant traverse tout.",
            },
            {
                "type": "ordering",
                "prompt": "Range ces intensités de la plus faible à la plus forte (U = 12 V) :",
                "items": ["R = 120 Ω", "R = 12 Ω", "R = 1 Ω"],
                "explanation": "Plus la résistance est faible, plus le courant est fort : "
                "0,1 A, 1 A puis 12 A.",
            },
        ]
    }
)


DEMO_SIM_BLOCKS = LessonContent.model_validate(
    {
        "blocks": [
            {
                "type": "text",
                "markdown": "Un pendule, une orbite, un défi : trois façons de "
                "*manipuler* une idée.",
            },
            {
                "type": "simulation",
                "title": "Le pendule simple",
                "variables": [
                    {"name": "th", "label": "Angle (rad)", "initial": "th0", "derivative": "w"},
                    {
                        "name": "w",
                        "label": "Vitesse angulaire",
                        "initial": "0",
                        "derivative": "-g/L*sin(th) - f*w",
                    },
                ],
                "params": [
                    {
                        "name": "L",
                        "label": "Longueur (m)",
                        "min": 0.2,
                        "max": 3,
                        "step": 0.1,
                        "default": 1,
                    },
                    {
                        "name": "g",
                        "label": "Gravité (m/s²)",
                        "min": 1,
                        "max": 25,
                        "step": 0.1,
                        "default": 9.81,
                    },
                    {
                        "name": "th0",
                        "label": "Angle de départ (rad)",
                        "min": 0.1,
                        "max": 3,
                        "step": 0.1,
                        "default": 1,
                    },
                    {
                        "name": "f",
                        "label": "Frottement",
                        "min": 0,
                        "max": 1,
                        "step": 0.05,
                        "default": 0,
                    },
                ],
                "duration": 10,
                "plot": ["th"],
                "trajectory": ["L*sin(th)", "-L*cos(th)"],
                "caption": "Allonge le fil : les oscillations ralentissent. Change g : "
                "sur la Lune, le pendule est bien plus lent.",
            },
            {
                "type": "scene3d",
                "title": "Une planète en orbite",
                "objects": [
                    {
                        "shape": "sphere",
                        "position": ["0", "0", "0"],
                        "rotation": ["0", "0", "0"],
                        "scale": ["1.5", "1.5", "1.5"],
                        "color": "#f59e0b",
                        "label": "Étoile",
                        "opacity": 1,
                    },
                    {
                        "shape": "sphere",
                        "position": ["r*cos(t*v/r)", "0", "r*sin(t*v/r)"],
                        "rotation": ["0", "0", "0"],
                        "scale": ["0.5", "0.5", "0.5"],
                        "color": "#3b82f6",
                        "label": "Planète",
                        "opacity": 1,
                    },
                ],
                "params": [
                    {
                        "name": "r",
                        "label": "Rayon de l'orbite",
                        "min": 2,
                        "max": 7,
                        "step": 0.5,
                        "default": 4,
                    },
                    {
                        "name": "v",
                        "label": "Vitesse",
                        "min": 0.5,
                        "max": 5,
                        "step": 0.5,
                        "default": 2,
                    },
                ],
                "animate": True,
                "camera": [0, 8, 12],
                "caption": "Tourne autour de la scène et change le rayon de l'orbite.",
            },
            {
                "type": "sandbox",
                "title": "Défi : vise la cible",
                "instructions": "Règle l'angle pour que le projectile touche la cible.",
                "height": 260,
                "is_exercise": True,
                "html": (
                    "<label>Angle : <input id=a type=range min=10 max=80 value=20>"
                    " <span id=v>20</span>°</label> <button id=go>Tirer</button>"
                    "<p id=msg></p><script>"
                    "const a=document.getElementById('a'),v=document.getElementById('v');"
                    "a.oninput=()=>v.textContent=a.value;"
                    "document.getElementById('go').onclick=()=>{"
                    "const r=Math.sin(2*a.value*Math.PI/180)*100;"
                    "const ok=Math.abs(r-87)<5;"
                    "document.getElementById('msg').textContent="
                    "'Portée : '+r.toFixed(0)+' m (cible à 87 m) '+(ok?'🎯':'');"
                    "if(ok)parent.postMessage({type:'cursus:result',correct:true},'*');};"
                    "</script>"
                ),
            },
        ]
    }
)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage : python -m scripts.seed_demo e-mail@du.compte")
    with get_sessionmaker()() as session:
        user = session.scalar(select(User).where(User.email == normalize_email(sys.argv[1])))
        if user is None:
            sys.exit(f"Aucun compte {sys.argv[1]} : crée-le d'abord dans l'application.")
        course = Course(
            user_id=user.id,
            topic="La loi d'Ohm",
            level="debutant",
            title="Démo : la loi d'Ohm",
            description="Cours de démonstration écrit à la main pour essayer chaque type de bloc.",
            provider="demo",
        )
        level = CourseLevel(
            position=0,
            level="debutant",
            title="Premiers circuits",
            description="Tension, courant, résistance, puis simulations et 3D.",
            notions=["loi d'Ohm", "résistances en série", "simulations"],
            status="ready",
        )
        modules = [
            Module(
                position=0,
                kind="recap",
                title="Résumé express",
                objectives=["Revoir l'essentiel du niveau en quelques minutes"],
                lessons=[
                    Lesson(
                        position=0,
                        kind="recap",
                        title="Résumé express : Premiers circuits",
                        summary="Fiche de rappel et petit test (à générer avec une IA).",
                    )
                ],
            ),
            Module(
                position=1,
                title="Tension, courant, résistance",
                objectives=["Savoir appliquer U = R·I"],
                lessons=[
                    Lesson(
                        position=0,
                        title="La loi d'Ohm en action",
                        summary="Manipuler U = R·I.",
                        blocks=[b.model_dump(mode="json") for b in DEMO_BLOCKS.blocks],
                    ),
                    Lesson(
                        position=1,
                        title="Résistances en série",
                        summary="Additionner des résistances.",
                    ),
                ],
            ),
            Module(
                position=2,
                title="Simulations et 3D",
                objectives=["Manipuler une simulation, une scène 3D et un mini-jeu"],
                lessons=[
                    Lesson(
                        position=0,
                        title="Pendule, orbite et projectile",
                        summary="Trois blocs du jalon 2.",
                        blocks=[b.model_dump(mode="json") for b in DEMO_SIM_BLOCKS.blocks],
                    ),
                ],
            ),
        ]
        for module in modules:
            module.course = course
            module.level = "debutant"
        level.modules = modules
        course.levels = [level]
        session.add(course)
        session.commit()
        print(f"Cours de démonstration créé (id {course.id}).")


if __name__ == "__main__":
    main()
