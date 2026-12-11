"""Ajoute un cours de démonstration écrit à la main (sans IA) pour essayer le lecteur de leçons.

Usage : uv run python -m scripts.seed_demo
La première leçon contient un exemple de chaque type de bloc. Les autres leçons seront
générées par l'IA à l'ouverture, comme pour n'importe quel cours.
"""

from app.courses.blocks import LessonContent
from app.db import get_sessionmaker
from app.models import Course, Lesson, Module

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
                "choices": ["double", "est divisée par deux", "ne change pas"],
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


def main() -> None:
    with get_sessionmaker()() as session:
        course = Course(
            topic="La loi d'Ohm",
            level="debutant",
            title="Démo : la loi d'Ohm",
            description="Cours de démonstration écrit à la main pour essayer chaque type de bloc.",
            provider="demo",
            modules=[
                Module(
                    position=0,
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
                )
            ],
        )
        session.add(course)
        session.commit()
        print(f"Cours de démonstration créé (id {course.id}).")


if __name__ == "__main__":
    main()
