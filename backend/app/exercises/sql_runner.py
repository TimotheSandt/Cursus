"""Outil SQL de l'assistant d'exercices, lancé dans un processus jetable (voir
`app/workshop/sandbox.py`).

Ce fichier tourne seul : `python -I sql_runner.py`, sans le reste de l'application, sans
réseau, dans un dossier temporaire vide, avec des limites de mémoire et de temps. Il lit sur
l'entrée standard {files: [{name, text}], query} : chaque fichier .sql est exécuté (schéma,
données), chaque .csv / .tsv devient une table, puis la requête est lancée sur cette base
SQLite en mémoire. Il écrit {text} : le résultat en tableau, ou l'erreur.

Aucun fichier n'est ouvert : ATTACH, DETACH et le chargement d'extensions sont refusés.
"""

import csv
import io
import json
import re
import sqlite3
import sys
from typing import Any

MAX_ROWS = 50
MAX_CELL = 80
MAX_TEXT = 6000


def _deny_files(action: int, *_: Any) -> int:
    if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _table_name(name: str) -> str:
    base = name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    clean = re.sub(r"\W+", "_", base).strip("_") or "donnees"
    return clean if not clean[0].isdigit() else f"t_{clean}"


def _value(text: str) -> Any:
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def load_csv(db: sqlite3.Connection, name: str, text: str, delimiter: str) -> str:
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if not rows:
        return f"{name} : vide"
    header = [re.sub(r"\W+", "_", h).strip("_") or f"c{i}" for i, h in enumerate(rows[0])]
    table = _table_name(name)
    cols = ", ".join(f'"{h}"' for h in header)
    db.execute(f'CREATE TABLE "{table}" ({cols})')
    marks = ", ".join("?" for _ in header)
    body = [
        [_value(c) for c in r[: len(header)]] + [None] * (len(header) - len(r)) for r in rows[1:]
    ]
    db.executemany(f'INSERT INTO "{table}" VALUES ({marks})', body)
    return f"{name} → table {table} ({len(body)} lignes)"


def _cell(value: Any) -> str:
    text = "NULL" if value is None else str(value)
    return text if len(text) <= MAX_CELL else text[: MAX_CELL - 1] + "…"


def table(cursor: sqlite3.Cursor) -> str:
    if cursor.description is None:
        return f"OK ({cursor.rowcount if cursor.rowcount >= 0 else 0} ligne(s) touchée(s))."
    names = [d[0] for d in cursor.description]
    rows = cursor.fetchmany(MAX_ROWS + 1)
    more = len(rows) > MAX_ROWS
    lines = [" | ".join(names), " | ".join("---" for _ in names)]
    lines += [" | ".join(_cell(v) for v in row) for row in rows[:MAX_ROWS]]
    if more:
        lines.append(f"… (plus de {MAX_ROWS} lignes, la suite n'est pas montrée)")
    if not rows:
        lines.append("(aucune ligne)")
    return "\n".join(lines)


def run(request: dict[str, Any]) -> str:
    db = sqlite3.connect(":memory:")
    db.set_authorizer(_deny_files)
    notes: list[str] = []
    for file in request.get("files") or []:
        name, text = str(file["name"]), str(file["text"])
        kind = name.rsplit(".", 1)[-1].lower()
        try:
            if kind == "sql":
                db.executescript(text)
                notes.append(f"{name} : exécuté")
            elif kind in ("csv", "tsv"):
                notes.append(load_csv(db, name, text, "\t" if kind == "tsv" else ","))
        except sqlite3.Error as exc:
            notes.append(f"{name} : erreur SQLite : {exc}")
    query = str(request.get("query") or "").strip()
    out = ["Base préparée : " + ("; ".join(notes) if notes else "aucun fichier")]
    if query:
        statements = [s for s in _split(query) if s.strip()]
        for statement in statements:
            try:
                cursor = db.execute(statement)
                out.append(f"> {statement.strip()[:200]}\n{table(cursor)}")
            except sqlite3.Error as exc:
                out.append(f"> {statement.strip()[:200]}\nErreur SQLite : {exc}")
    text = "\n\n".join(out)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n… (sortie coupée)"


def _split(query: str) -> list[str]:
    """Découpe en instructions complètes (un « ; » dans une chaîne ne coupe pas)."""
    parts: list[str] = []
    start = 0
    for i, char in enumerate(query):
        if char == ";" and sqlite3.complete_statement(query[start : i + 1]):
            parts.append(query[start : i + 1])
            start = i + 1
    if query[start:].strip():
        parts.append(query[start:])
    return parts


def main() -> None:
    try:
        text = run(json.loads(sys.stdin.read()))
    except Exception as exc:  # tout échec revient comme texte à l'IA
        text = f"Échec de l'outil : {type(exc).__name__} : {str(exc)[:200]}"
    sys.stdout.write(json.dumps({"text": text}))


if __name__ == "__main__":
    main()
