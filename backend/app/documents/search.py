"""Recherche plein texte BM25 dans les passages des documents.

Choix (jalon 3) : recherche lexicale en Python plutôt que des embeddings. Elle ne demande
ni modèle à télécharger ni clé d'API, marche avec n'importe quel fournisseur d'IA et suffit
pour la bibliothèque personnelle d'un seul utilisateur. Des embeddings (pgvector) pourront
s'ajouter si la recherche par sens devient nécessaire.
"""

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

STOPWORDS = set(
    """a au aux avec ce ces cet cette dans de des du elle en est et etre eux il ils je la le
    les leur lui ma mais me meme mes moi mon ne nos notre nous on ou par pas pour qu que qui sa
    se ses son sur ta te tes toi ton tu un une vos votre vous y d l j m n s t c qu sont ont
    the of and to in is are for on with as by be this that it an or from at""".split()
)


def normalize(word: str) -> str:
    word = unicodedata.normalize("NFD", word.lower())
    word = "".join(ch for ch in word if unicodedata.category(ch) != "Mn")
    # Racinisation très légère : pluriels et quelques terminaisons fréquentes.
    for suffix in ("ements", "ement", "ations", "ation", "ites", "ite", "es", "s", "x", "e"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[\w]+", text, flags=re.UNICODE)
    tokens = [normalize(w) for w in words]
    return [t for t in tokens if len(t) >= 2 and t not in STOPWORDS and not t.isdigit()]


@dataclass(frozen=True)
class Hit:
    index: int
    score: float


def bm25(
    query: str, passages: list[str], k: int = 6, k1: float = 1.5, b: float = 0.75
) -> list[Hit]:
    """Renvoie les `k` passages les plus pertinents (indices dans `passages`)."""
    terms = set(tokenize(query))
    if not terms or not passages:
        return []
    docs = [Counter(tokenize(p)) for p in passages]
    lengths = [sum(d.values()) for d in docs]
    avg = sum(lengths) / len(docs) or 1
    n = len(docs)
    idf = {
        t: math.log(1 + (n - df + 0.5) / (df + 0.5))
        for t in terms
        if (df := sum(1 for d in docs if t in d))
    }
    hits = []
    for i, (doc, length) in enumerate(zip(docs, lengths, strict=True)):
        score = 0.0
        for term, weight in idf.items():
            tf = doc.get(term, 0)
            if tf:
                score += weight * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / avg))
        if score > 0:
            hits.append(Hit(i, score))
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:k]
