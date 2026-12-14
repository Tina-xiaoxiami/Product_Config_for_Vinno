"""Select authored clauses without changing the stored question or answer revision."""

from __future__ import annotations

import re

MARKET_NAMES = {"domestic": "国内", "overseas": "海外"}
_MARKETS = {"国内": "domestic", "中国区": "domestic", "海外": "overseas", "国外": "overseas"}
_VERSION = r"[0-9]+(?:\.[0-9]+){2,3}"
_MARKET_PATTERN = r"国内|中国区|海外|国外"
_CLAUSE = re.compile(
    rf"(?:^|[，,；;。\n]|(?:但|而)(?={_MARKET_PATTERN}))"
    rf"[ \t]*(?:[-*•][ \t]+)?(?:但|而)?[ \t]*(?:目前|当前|仅)?(?=(?:{_MARKET_PATTERN}|(?:软件版本|版本)?[ \t]*{_VERSION}))"
    rf"(?:(?P<market>{_MARKET_PATTERN})(?:市场|版)?[ \t]*)?"
    rf"(?:(?:软件版本|版本)?[ \t]*(?P<version>{_VERSION})(?![\d.])[ \t]*(?:版本|版)?[ \t]*)?"
    r"(?:[：:]|(?=(?:部分|仅|目前|当前|不|未|已|暂不|暂未)?(?:支持|提供|开放|配置|标配|选配|启用|可用|不可用|待确认|待核实|不确定)))"
)


def _version_key(value):
    if value is None:
        return None
    return ".".join(part.lstrip("0") or "0" for part in value.split("."))


def _clauses(value: str):
    matches = list(_CLAUSE.finditer(value))
    clauses = []
    for index, match in enumerate(matches):
        market = _MARKETS.get(match["market"])
        version = _version_key(match["version"])
        if not (market or version):
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(value)
        body = value[match.end():end].strip().rstrip("，,；;").rstrip()
        if body:
            clauses.append((market, version, body))
    return clauses


def _matching_text(value: str, market: str | None, version: str | None):
    clauses = _clauses(value)
    if not clauses:
        return False, None, ""
    selected = [clause for clause in clauses if
                (not market or clause[0] is None or clause[0] == market) and
                (not version or clause[1] is None or clause[1] == version)]
    labels = {label for m, v, _ in selected if (label := " · ".join(filter(None, [MARKET_NAMES.get(m), v])))}
    label = next(iter(labels)) if len(labels) == 1 else ""
    # Keep labels on unresolved axes and on each branch of a compound answer.
    text = "\n\n".join(
        f"{prefix}：{body}" if (prefix := " · ".join(filter(None, [MARKET_NAMES.get(m), v]))) else body
        for m, v, body in selected
    )
    return True, text, label or ("按答案所列条件" if selected else "")


def project_answer(answer: dict, *, market: str | None, version: str | None):
    version = _version_key(version) if version and re.fullmatch(r"\d+(?:\.\d+){1,3}", version) else None
    recognized, text, label = _matching_text(answer["answer_text"], market, version)
    if not recognized:
        return answer, False
    if not text:
        return None, True
    if not market and not version:
        return {**answer, "condition_label": label}, False
    display = answer.get("display_answer_text")
    if display:
        _, display, _ = _matching_text(display, market, version)
    return {**answer, "answer_text": text, "display_answer_text": display,
            "condition_label": label or None}, False


def apply_answer_conditions(result: dict, *, market: str | None, version: str | None) -> dict:
    """Only adapt the query response. The item used for editing stays complete."""
    if result.get("answer"):
        answer, missing = project_answer(result["answer"], market=market, version=version)
        result["answer"] = answer
        if missing:
            label = " · ".join(filter(None, [MARKET_NAMES.get(market), version]))
            result.update(status="condition_missing", match_type="none", similarity=0,
                          answer_condition_notice=f"这条问答暂未记录「{label}」的结论。")
    if result.get("related_answers"):
        related = []
        for item in result["related_answers"]:
            answer, _ = project_answer(item["answer"], market=market, version=version)
            if answer is not None:
                related.append({**item, "answer": answer})
        result["related_answers"] = related
    return result
