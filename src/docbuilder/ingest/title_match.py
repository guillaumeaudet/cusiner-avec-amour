"""Fuzzy title matching between INDEX entries and source .docx files.

Index titles and file stems differ on accents, case, punctuation, spelling
("BETTERAVES" vs "Bettraves"), connectors ("d'orzo" vs "_orzo"), and word
order. Scoring is deterministic so index-driven builds are reproducible.
"""

import difflib
import re
import unicodedata

# French connector words with no matching value (from either side).
_STOPWORDS = frozenset(
    {"a", "au", "aux", "de", "des", "d", "du", "en", "et", "la", "le", "les",
     "l", "ou", "se"}
)

# A pair whose score is below this threshold is not considered a match.
# Chosen via a full-corpus audit: every true pair sits at >= 0.587 while the
# highest-scoring false pair ("TARTE AU SUIF" family) stays at <= 0.45.
MIN_SCORE = 0.55

# difflib ratio accepted only above this floor (typo rescue).
_SEQ_RESCUE = 0.85


def normalize(text: str) -> str:
    """Accent/case/punctuation-insensitive normal form with collapsed spaces."""
    nfkd = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in nfkd if not unicodedata.combining(c))
    # Parenthetical annotations ("(2 pages)", "(le meilleur)") are noise and
    # must go before punctuation flattening dissolves their delimiters.
    plain = re.sub(r"\([^)]*\)", " ", plain)
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-z]+", " ", plain.casefold())).strip()


def tokens(text: str) -> set[str]:
    """Normalized single-token words, singularized, minus stopwords."""
    out: set[str] = set()
    for word in normalize(text).split():
        if word in _STOPWORDS:
            continue
        if re.fullmatch(r"\d+", word):
            continue
        if len(word) >= 4 and word.endswith(("s", "x")) and not word.endswith(("ss", "ix")):
            word = word[:-1]
        out.add(word)
    return out


def pair_score(query: str, candidate: str) -> float:
    """Score how well an index title matches a file stem (0.0..1.0).

    Coverage (share of query tokens found in the candidate) dominates; token
    Jaccard adds precision so superset-only titles score lower. A high difflib
    ratio rescues misspellings.
    """
    query_tokens = tokens(query)
    candidate_tokens = tokens(candidate)
    if not query_tokens or not candidate_tokens:
        return 0.0

    found = query_tokens & candidate_tokens
    coverage = len(found) / len(query_tokens)
    jaccard = len(found) / len(query_tokens | candidate_tokens)
    # Single-token queries are too weak a signal (typical Word continuation
    # lines); require a strong token overlap instead (BLIND matches such as
    # "mijoteuse" → "Cubes de porc à la mijoteuse" are the trap this avoids).
    if len(query_tokens) == 1 and jaccard < 0.5:
        coverage = 0.0
    subs_score = 0.7 * coverage + 0.3 * jaccard

    seq = difflib.SequenceMatcher(None, normalize(query), normalize(candidate))
    seq_score = seq.ratio() if seq.ratio() >= _SEQ_RESCUE else 0.0

    return max(subs_score, seq_score)
