"""Conservative, reusable matching of configuration rows to descriptive text."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from functools import lru_cache


Match = dict[str, object]

_HEADING = re.compile(r"^\d{1,2}(?:(?:\.\d{1,3})+\.?\s*|[.、]\s*)(?=[A-Za-z0-9\u3400-\u9fff])")
_BULLET = re.compile(r"^[\s]*[•●▪◆◇■□]\s*")
_PAGE_NOISE = re.compile(r"^(?:\d+$|\d{6,}\s+\d+\s*$|产品规格参数随版本迭代)")
_TOC = re.compile(r"\.{5,}\s*\d+\s*$")
_PROBE_CODE = re.compile(r"(?<![A-Z0-9])(?:[A-Z]{1,3}\d{1,2}-\d{1,2}[A-Z]{0,2}|BP\d-\d)(?![A-Z0-9])")
_GUIDE_CODE = re.compile(r"(?<![A-Z0-9])NG-[A-Z0-9-]+(?![A-Z0-9])")
_SENTENCE_SPLIT = re.compile(r"(?<=[。！？；;])\s*|\n+")
_DEFINITION_CUES = ("用于", "通过", "支持", "能够", "实现", "采用", "自动", "提供", "提高", "适用于",
                    "适配", "该", "used for", "supports", "provides", "automatically", "allows", "enables")


@lru_cache(maxsize=2048)
def _norm(value: str) -> str:
    value = " ".join(unicodedata.normalize("NFKC", value).casefold().split())
    # PDF extraction inconsistently inserts spaces around Latin mode letters:
    # 彩色 M 型 and 彩色M型 are the same identity, while English word spaces
    # (Feature Alpha) must remain meaningful.
    value = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[a-z0-9\u3400-\u9fff])", "", value)
    return re.sub(r"(?<=[a-z0-9])\s+(?=[\u3400-\u9fff])", "", value)


def _terms(names: list[str]) -> tuple[str, ...]:
    values = {_norm(name) for name in names if len(_norm(name)) >= 2}
    # A longer alias is safer and makes the common-case substring check cheaper.
    return tuple(sorted(values, key=lambda value: (-len(value), value)))


def item_codes(names: list[str], category: str) -> set[str]:
    """Return identity-bearing model codes used to detect snapshot collisions."""
    source = "\n".join(unicodedata.normalize("NFKC", name).upper() for name in names)
    category_key = category.casefold()
    if "needle guide" in category_key or "biopsy guide" in category_key or "穿刺架" in category:
        return {value.upper() for value in _GUIDE_CODE.findall(source)}
    if "probe" in category_key or "探头" in category:
        return {value.upper() for value in _PROBE_CODE.findall(source)}
    return set()


def _has_term(text: str, terms: tuple[str, ...]) -> bool:
    for term in terms:
        start = 0
        while (index := text.find(term, start)) >= 0:
            end = index + len(term)
            before_ascii_word = index > 0 and text[index - 1].isascii() and text[index - 1].isalnum()
            after_ascii_word = end < len(text) and text[end].isascii() and text[end].isalnum()
            if ((not term[0].isascii() or not term[0].isalnum() or not before_ascii_word)
                    and (not term[-1].isascii() or not term[-1].isalnum() or not after_ascii_word)):
                return True
            start = index + 1
    return False


def _reflow(lines: list[str]) -> str:
    value = "\n".join(line.strip() for line in lines if line.strip())
    value = re.sub(r"(?<=[\u3400-\u9fff])\n|\n(?=[\u3400-\u9fff])", "", value)
    return " ".join(value.split())


def _bullet_groups(lines: list[str]) -> list[str]:
    groups: list[list[str]] = []
    for line in lines:
        if _BULLET.match(line):
            groups.append([_BULLET.sub("", line)])
        elif line in {'线阵部分', '凸阵部分'}:
            groups.append([line])
        elif groups:
            groups[-1].append(line)
    return [_reflow(group) for group in groups]


def _whitepaper(text: str, terms: tuple[str, ...], category: str, ipn: str,
                requires_ipn: bool, codes: set[str]) -> Match:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    starts = [index for index, line in enumerate(lines) if _HEADING.match(line)]
    matches: list[Match] = []
    for start, end in zip(starts, [*starts[1:], len(lines)]):
        first_bullet = next((index for index in range(start + 1, end) if _BULLET.match(lines[index])), end)
        heading = _reflow(lines[start:first_bullet])
        body_lines = [line for line in lines[first_bullet:end] if not _PAGE_NOISE.match(line)]
        block_norm = _norm("\n".join([heading, *body_lines]))
        if not _has_term(block_norm, terms):
            continue
        if requires_ipn and not _has_term(block_norm, (_norm(ipn),)):
            continue
        groups = _bullet_groups(body_lines)
        body = "\n".join(groups)
        if not body or _TOC.search(body):
            continue
        category_key = category.casefold()
        is_guide = "guide" in category_key or "穿刺架" in category
        if is_guide:
            # Select only the matching compatibility bullet, while retaining
            # its probe heading as the necessary relationship context.
            selected = [group for group in groups if _has_term(_norm(group), terms)]
            selected = list(dict.fromkeys(selected))
            if len(selected) != 1:
                continue
            body = selected[0]
            if codes:
                identities = []
                for code in sorted(codes):
                    found = re.search(rf"(?<![A-Z0-9]){re.escape(code)}(?![A-Z0-9-])(?:\([^)]*\))?", body, re.I)
                    if found:
                        identities.append(found.group(0))
                if len(identities) != 1:
                    continue
                # Single-guide relations are verbatim; in a list cite only the
                # exact designated guide and its own gauge under the probe heading.
                if len(_GUIDE_CODE.findall(body.upper())) > 1:
                    body = identities[0]
                body = heading + "\n" + body
        elif not _has_term(_norm(heading), terms):
            # A named, descriptive bullet is a valid fallback even when its
            # surrounding section has a broader title.
            selected = [group for group in groups if _has_term(_norm(group), terms)
                        and any(cue.casefold() in _norm(group) for cue in _DEFINITION_CUES)]
            selected = list(dict.fromkeys(selected))
            if len(selected) != 1:
                continue
            body = selected[0]
        matches.append({"section": _reflow([heading]), "excerpt": body if len(body) <= 650 else body[:649] + "…",
                        "rank": 0 if _has_term(_norm(heading), terms) or is_guide else 1})
    if not matches:
        return {}
    best_rank = min(m["rank"] for m in matches)
    best = [m for m in matches if m["rank"] == best_rank]
    return best[0] if len(best) == 1 else {}


def _manual(text: str, terms: tuple[str, ...], category: str, ipn: str) -> Match:
    lines = [line.strip() for line in text.splitlines() if line.strip() and not _PAGE_NOISE.match(line.strip())]
    category_key = category.casefold()
    is_probe = "probe" in category_key or "探头" in category
    is_guide = "guide" in category_key or "穿刺架" in category
    manual_bullets = _bullet_groups(lines)

    candidates: list[str] = []
    if is_guide:
        # A guide-to-probe relation is useful evidence, but neighbouring guide
        # specifications must never be swept into the excerpt.
        candidates = [line for line in lines if _has_term(_norm(line), terms)]
    elif is_probe:
        candidates = [line for line in lines if _has_term(_norm(line), terms)]
    else:
        # Reflow first so PDF hard wraps do not turn a definition into a half
        # sentence. Sentence punctuation remains intact after reflow.
        candidates = [part.strip() for part in _SENTENCE_SPLIT.split(_reflow(lines)) if part.strip()]
        # A PDF bullet can span sentences or swallow a following heading.
        # Keep a specification on its own line and do not quote the entire block.
        candidates.extend(_BULLET.sub('', line) for line in lines if _BULLET.match(line)
                          and not any(char in line for char in '。！？；'))
        candidates = [part for part in candidates if _has_term(_norm(part), terms)]

    accepted: list[str] = []
    normalized_ipn = _norm(ipn)
    for candidate in candidates:
        if _TOC.search(candidate) or _PAGE_NOISE.match(candidate) or len(candidate) < 8 or '......' in candidate:
            continue
        if is_guide:
            other_guides = {code.upper() for code in _GUIDE_CODE.findall(candidate)}
            wanted = {code.upper() for term in terms for code in _GUIDE_CODE.findall(term.upper())}
            if len(other_guides - wanted) > 0:
                continue
            if not ("探头" in candidate or "适用" in candidate or "配套" in candidate or normalized_ipn in _norm(candidate)):
                continue
        elif is_probe:
            # Reject dense tables and lists: one row may mention the requested
            # probe, but it does not independently define it.
            if len(_PROBE_CODE.findall(candidate.upper())) != 1:
                continue
            if not any(word in candidate for word in ("凸阵", "线阵", "相控阵", "腔内", "体表", "用于", "适用", "介入引导")):
                continue
        elif not any(cue.casefold() in _norm(candidate) for cue in _DEFINITION_CUES):
            explicit_bullet = candidate in manual_bullets and bool(
                re.search(r"[:：]|\d\s*(?:mm|mhz|级|种|°|%)", candidate, re.I)
            )
            if not explicit_bullet:
                continue
        if (not is_probe and not is_guide and ('例如' in candidate or '如图' in candidate)
                and not _has_term(_norm(candidate.split('例如')[0].split('如图')[0]), terms)):
            continue
        accepted.append(_reflow([_BULLET.sub("", candidate)]))
    accepted = list(dict.fromkeys(accepted))
    if len(accepted) != 1:
        return {}
    return {"section": "说明书定义" if not (is_probe or is_guide) else ("探头" if is_probe else "穿刺架"),
            "excerpt": accepted[0][:650], "rank": 0 if (is_probe or is_guide) else 1}


def description_matcher(
    names: list[str], category: str, ipn: str, ambiguous_codes: set[str]
) -> Callable[[str, str], Match]:
    """Compile a cheap, exact matcher for one frozen configuration row.

    ``ambiguous_codes`` is built from the complete snapshot.  A probe model in
    that set is deliberately unmatchable unless the source also contains its
    IPN; a model name alone cannot identify the configured product.
    """
    category_key = category.casefold()
    is_probe = "probe" in category_key or "探头" in category
    codes = item_codes(names, category)
    terms = tuple(dict.fromkeys([*_terms(names), *(_norm(code) for code in sorted(codes))]))
    ipn_term = _norm(ipn)
    requires_ipn = bool(codes & ambiguous_codes)

    def match(text: str, document_type: str) -> Match:
        if not text or not terms:
            return {}
        if is_probe and not codes:
            return {}
        normalized = _norm(text)
        # Cheap prefilter: callers can safely invoke this over every chunk.
        if not _has_term(normalized, terms):
            return {}
        kind = document_type.casefold()
        if kind == "whitepaper":
            return _whitepaper(text, terms, category, ipn, requires_ipn, codes)
        if kind in {"manual", "instructions", "user_manual", "说明书"}:
            if requires_ipn:
                # Manual candidates are deliberately line/sentence sized; the
                # IPN must identify that candidate, not merely the same page.
                scoped = [part for part in text.splitlines() if _has_term(_norm(part), terms) and _has_term(_norm(part), (ipn_term,))]
                if not scoped:
                    return {}
                text = "\n".join(scoped)
            return _manual(text, terms, category, ipn)
        return {}

    return match
