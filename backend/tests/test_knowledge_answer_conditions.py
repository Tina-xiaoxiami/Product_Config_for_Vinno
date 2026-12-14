import pytest

from app.services.knowledge_answer_conditions import apply_answer_conditions, project_answer


@pytest.mark.parametrize(("market", "expected"), [
    ("domestic", "国内：支持"),
    ("overseas", "海外：不支持。"),
])
def test_market_projection_uses_the_literal_clause(market, expected):
    source = {"answer_text": "国内支持，但海外不支持。", "display_answer_text": "国内支持，但海外不支持。"}
    projected, missing = project_answer(source, market=market, version=None)
    assert not missing
    assert projected["answer_text"] == projected["display_answer_text"] == expected
    assert "但海外" in source["answer_text"]


def test_version_and_market_are_independent_conditions():
    source = {"answer_text": "国内 1.14.80：支持；国内 1.14.82：不支持；海外 1.14.80：不支持"}
    first, _ = project_answer(source, market="domestic", version="1.14.80")
    assert first["answer_text"] == "国内 · 1.14.80：支持"
    assert project_answer(source, market="overseas", version="1.14.82") == (None, True)
    by_version, _ = project_answer(source, market=None, version="1.14.80")
    assert by_version["answer_text"] == "国内 · 1.14.80：支持\n\n海外 · 1.14.80：不支持"


def test_missing_market_does_not_reuse_the_other_conclusion():
    source = {"answer_text": "仅国内支持。"}
    result = apply_answer_conditions({"status": "answered", "answer": source}, market="overseas", version=None)
    assert result["status"] == "condition_missing"
    assert result["answer"] is None
    assert "海外" in result["answer_condition_notice"]


def test_unqualified_answers_and_unfiltered_queries_preserve_author_text():
    source = {"answer_text": "国内支持，海外不支持"}
    unfiltered, missing = project_answer(source, market=None, version=None)
    assert not missing and unfiltered["answer_text"] == source["answer_text"]
    assert unfiltered["condition_label"] == "按答案所列条件"
    general = {"answer_text": "支持，请按实际配置操作。"}
    assert project_answer(general, market="overseas", version="1.14.80") == (general, False)
