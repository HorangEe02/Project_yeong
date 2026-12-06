"""
카테고리별 특화 LLM 프롬프트.

YOLO 분류 결과(Top-1)를 기반으로 해당 부품 유형에 최적화된
분석 지시문을 생성한다. 범용 프롬프트 대비 정확도 대폭 향상.
"""

from __future__ import annotations


# ── 카테고리별 특화 지시문 ──
# key: YOLO 카테고리명 (또는 그 패턴), value: 부품 유형 설명 + 분석 포인트

_CATEGORY_HINTS: dict[str, str] = {}

_PATTERN_HINTS: dict[str, str] = {}


def get_category_prompt(category: str, confidence: float = 0.0) -> str:
    """YOLO 카테고리에 맞는 특화 프롬프트 섹션을 반환.

    Args:
        category: YOLO 분류 카테고리명
        confidence: 분류 신뢰도 (0.0~1.0)

    Returns:
        카테고리 특화 지시문. 매칭 안 되면 빈 문자열.
    """
    if not category:
        return ""

    # 1) 정확한 카테고리명 매칭
    if category in _CATEGORY_HINTS:
        hint = _CATEGORY_HINTS[category]
        conf_label = "HIGH" if confidence >= 0.8 else "MEDIUM" if confidence >= 0.5 else "LOW"
        return (
            f"\n=== CATEGORY-SPECIFIC ANALYSIS GUIDE (YOLO: {category}, confidence: {conf_label}) ===\n"
            f"{hint}\n"
            f"=== END CATEGORY GUIDE ===\n"
        )

    # 2) 패턴 매칭 (카테고리명의 언더스코어/공백 제거 후 소문자 비교)
    cat_lower = category.lower().replace("_", " ")
    for pattern, hint in _PATTERN_HINTS.items():
        if pattern in cat_lower:
            conf_label = "HIGH" if confidence >= 0.8 else "MEDIUM" if confidence >= 0.5 else "LOW"
            return (
                f"\n=== CATEGORY-SPECIFIC ANALYSIS GUIDE (YOLO: {category}, confidence: {conf_label}) ===\n"
                f"{hint}\n"
                f"=== END CATEGORY GUIDE ===\n"
            )

    return ""


def build_yolo_correction_directive(
    category: str, confidence: float, top_k: list[tuple[str, float]] | None = None,
) -> str:
    """YOLO 교정 지시문. 높은 신뢰도일 때 LLM이 모순하지 않도록 강제.

    Returns:
        교정 지시문 문자열.
    """
    if not category or confidence < 0.5:
        return ""

    parts = []
    if confidence >= 0.8:
        parts.append(
            f"\n**IMPORTANT**: The automated YOLO classifier identified this as "
            f"'{category}' with {confidence:.0%} confidence. "
            f"This classification is highly reliable. "
            f"Do NOT contradict this classification unless you see clear visual evidence otherwise. "
            f"If you agree, confirm it. If you disagree, explain specifically what you see that differs."
        )
    elif confidence >= 0.5:
        parts.append(
            f"\n**Note**: The automated classifier suggests this is '{category}' "
            f"({confidence:.0%} confidence). "
            f"Verify this classification based on the image. "
            f"If it seems incorrect, suggest the correct category."
        )

    if top_k and len(top_k) > 1:
        alt = ", ".join(f"{c}({s:.0%})" for c, s in top_k[1:4])
        parts.append(f"Alternative candidates: {alt}")

    return "\n".join(parts)
