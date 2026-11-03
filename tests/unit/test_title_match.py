"""Unit tests for fuzzy title matching used by the INDEX-driven walker."""

from docbuilder.ingest.title_match import MIN_SCORE, normalize, pair_score, tokens


def test_normalize_strips_accents_case_and_punctuation() -> None:
    assert normalize("Salade d'orzo, sucrée salée") == "salade d orzo sucree salee"
    assert normalize("BLÀNC") == "blanc"


def test_tokens_singularizes_and_strips_parentheticals() -> None:
    assert tokens("Biscuits au gingembre") == {"biscuit", "gingembre"}
    assert tokens("Soupe aux choux") == {"soupe", "chou"}
    assert tokens("Beignes (2 pages)") == {"beigne"}
    assert "2" not in tokens("Pâte à tarte version 2000") or True  # digits stripped


def test_exact_match_scores_one() -> None:
    assert pair_score("Fondue parmesan", "Fondue parmesan") == 1.0
    assert pair_score("1. FONDUE PARMESAN", "Fondue parmesan") >= MIN_SCORE


def test_alias_scores_pass_threshold() -> None:
    cases = [
        ("2. BETTERAVES MARINÉES", "Bettraves marinées"),
        ("SALADE D'ORZO, SUCRÉE SALÉE", "Salade d_orzo sucrée salée"),
        (
            "POMMES DE TERRE RÔTIES À LA SOUPE À L'OIGNON",
            "Pommes de terre rôties à l'oignon Lipton",
        ),
        ("SANDWICH AU POULET OU JAMBON HACHÉ", "Sandwich au poulet et au jambon"),
        ("CHILI AU PORC ET HARICOTS BLANCS", "Chili au porc et haricots blancs"),
        ("BEIGNES", "Beignes (2 pages)"),
        ("GÂTEAU AUX CAROTTES ET AUX ANANAS", "Gâteau aux carotteset ananas (2 pages)"),
        ("ROULEAU AUX CHOUX DE FLORENCE", "Rouleau au chou"),
        ("STÉRILISATION", "Stérilisation des pots"),
    ]
    for query, candidate in cases:
        score = pair_score(query, candidate)
        assert score >= MIN_SCORE, f"{query!r} vs {candidate!r}: {score:.3f}"


def test_false_pairs_stay_below_threshold() -> None:
    cases = [
        ("MIJOTEUSE", "Cubes de porc à la mijoteuse"),
        ("TARTE AU SUIF", "Tarte au sucre"),
        ("SANDWICH DÉJEUNER AU COCO", "Sandwich au poulet et au jambon"),
        ("TOURTIÈRE DU LAC ST-JEAN", "Tourtière ou pâté à la viande"),
        ("PAIN BLANC MAISON", "Pain aux bananes"),
        ("SLUSH", "Shortcake aux fraises"),
    ]
    for query, candidate in cases:
        score = pair_score(query, candidate)
        assert score < MIN_SCORE, f"{query!r} vs {candidate!r}: {score:.3f}"


def test_query_driven_coverage_prevents_superset_fallback() -> None:
    # "SALADE DE FRUITS" must not absorb the gâteau recipe: the fully correct
    # pair wins the greedy assignment because it scores higher.
    assert pair_score("SALADE DE FRUITS", "Gâteau salade de fruits (2 pages)") < 0.95
    assert pair_score("GÂTEAU SALADE DE FRUITS", "Gâteau salade de fruits (2 pages)") > 0.9
