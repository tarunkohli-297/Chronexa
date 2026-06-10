# ai_engine/health_score.py  — Compatibility wrapper
# ─────────────────────────────────────────────────────────────────────────────
# analyzer.py ke build_report() mein ALREADY compute_health_score() hai.
# Yeh file ek compatibility wrapper hai taaki koi bhi old import:
#   "from ai_engine.health_score import calculate_health_score"
# kaam karta rahe bina kuch toda.
# ─────────────────────────────────────────────────────────────────────────────

from ai_engine.analyzer import compute_health_score, compute_risk_level


def calculate_health_score(normalized_values: list,
                            conditions=None,
                            risk_level: str = 'Low') -> float:
    """
    FIXED wrapper.
    Old report_service passed conditions as list of dicts:
        [{'condition': 'Anaemia', 'risk': 'Moderate'}, ...]
    analyzer.compute_health_score() expects list of strings.
    This handles both formats transparently.

    Args:
        normalized_values: Output list from normalize_values()
        conditions:        List of str or list of dict with 'condition' key
        risk_level:        Ignored (kept for backward-compat signature)

    Returns:
        float health score 0-100
    """
    conditions = conditions or []
    cond_strs  = [
        c.get('condition', str(c)) if isinstance(c, dict) else str(c)
        for c in conditions
    ]
    return float(compute_health_score(normalized_values, cond_strs))


def calculate_risk(normalized_values: list,
                   conditions=None,
                   score: int = None) -> str:
    """
    FIXED wrapper. Returns 'High' | 'Moderate' | 'Low' (title case).

    Args:
        normalized_values: Output list from normalize_values()
        conditions:        List of str or list of dict with 'condition' key
        score:             Pre-computed health score (optional; computed if None)

    Returns:
        str: 'High', 'Moderate', or 'Low'
    """
    conditions = conditions or []
    cond_strs  = [
        c.get('condition', str(c)) if isinstance(c, dict) else str(c)
        for c in conditions
    ]
    if score is None:
        score = compute_health_score(normalized_values, cond_strs)
    risk = compute_risk_level(normalized_values, cond_strs, int(score))
    # analyzer returns uppercase ('HIGH') → return title case ('High')
    return risk.title()