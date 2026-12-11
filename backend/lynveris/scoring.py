"""Shared risk thresholds: every analyzer maps its 0-100 score to a verdict through here."""

HIGH_RISK_MIN = 70
CAUTION_MIN = 38


def verdict_for_score(score: int) -> tuple[str, str]:
    """Map a 0-100 risk score to (verdict, default title)."""
    if score >= HIGH_RISK_MIN:
        return "high", "Nguy cơ lừa đảo cao"
    if score >= CAUTION_MIN:
        return "caution", "Cần thận trọng xác minh"
    return "no_signs", "Chưa phát hiện dấu hiệu lừa đảo"
