"""category_prompts 테스트"""

from core import category_prompts


def test_category_prompt_is_general_for_any_category():
    assert category_prompts._CATEGORY_HINTS == {}
    assert category_prompts._PATTERN_HINTS == {}
    general = category_prompts.get_category_prompt("")
    assert category_prompts.get_category_prompt("shafts") == general
    assert category_prompts.get_category_prompt("Shafts", 0.9) == general
