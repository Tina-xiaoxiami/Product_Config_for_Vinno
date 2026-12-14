"""One explicit query scope shared by matching, evidence, queues and snapshots."""

from __future__ import annotations

import json
import re
import unicodedata

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


SCOPE_FIELDS = ("country", "market", "product_model_id", "software_version")
REQUIRED_SCOPE_FIELDS = ("market", "product_model_id", "software_version")
STORED_FIELDS = {*SCOPE_FIELDS, "model_name", "series_name"}
_A_SERIES = re.compile(r"(?<![a-z0-9])(?:vinno\s*)?a(?:\s*系列|[0-9]+[a-z]*)(?![a-z0-9])", re.I)
_V_SERIES = re.compile(r"(?<![a-z0-9])(?:vinno\s*\d+|v(?:\s*系列|\d+(?:iq|pro|exp|[sep])?))(?![a-z0-9])", re.I)


def a_only_question(question: str) -> bool:
    return bool(_A_SERIES.search(question) and not _V_SERIES.search(question))


class KnowledgeScopeError(ValueError):
    pass


class KnowledgeScopeUnavailable(KnowledgeScopeError):
    pass


def missing_scope_fields(scope: dict | None) -> list[str]:
    return [name for name in REQUIRED_SCOPE_FIELDS if not (scope or {}).get(name)]


def scope_key(scope: dict | None) -> str:
    return json.dumps(scope, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if scope else ""


def is_general_scope(scope: dict) -> bool:
    return scope.get("applicability") == "general"


def _model_key(name):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name or "")).casefold()


def scopes_overlap(left: dict, right: dict) -> bool:
    for name in ("country", "market", "software_version"):
        if left.get(name) and right.get(name) and left[name] != right[name]:
            return False
    if left.get("product_model_id") and right.get("product_model_id"):
        return left["product_model_id"] == right["product_model_id"]
    names = [_model_key(scope.get("model_name")) for scope in (left, right)]
    return not all(names) or names[0] == names[1]


def general_scope_covers(stored: dict, requested: dict) -> bool:
    return scopes_overlap(stored, requested) and all(
        not stored.get(name) or requested.get(name)
        for name in ("country", "market", "model_name", "software_version")
    )


def _validate_general_scope(scope: dict) -> None:
    if set(scope) != STORED_FIELDS | {"applicability"} or not missing_scope_fields(scope):
        raise ValueError("invalid general scope")
    market, model, version = (scope[name] for name in REQUIRED_SCOPE_FIELDS)
    if market not in (None, "domestic", "overseas") or scope["country"] is not None:
        raise ValueError("invalid market")
    if version is not None and (not isinstance(version, str)
            or not re.fullmatch(r"\d+(?:\.\d+){1,3}", version) or len(version) > 80
            or version != ".".join(str(int(part)) for part in version.split("."))):
        raise ValueError("invalid version")
    name, series = scope["model_name"], scope["series_name"]
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise ValueError("invalid model name")
    if model is not None:
        if type(model) is not int or model <= 0 or not name or not isinstance(series, str):
            raise ValueError("invalid model identity")
        _check_series_market(series, market)
    elif series is not None or (market and name):
        raise ValueError("incomplete market model identity")


def stored_scope(key: str) -> dict | None:
    if not key:
        return None
    try:
        scope = json.loads(key)
        if isinstance(scope, dict) and is_general_scope(scope):
            _validate_general_scope(scope)
            if scope_key(scope) != key:
                raise ValueError("noncanonical stored scope")
            return scope
        if not isinstance(scope, dict) or set(scope) != STORED_FIELDS or missing_scope_fields(scope):
            raise ValueError("invalid stored scope")
        values = _normalized_values(scope)
        if any(scope[name] != values[name] for name in SCOPE_FIELDS):
            raise ValueError("nonnormalized scope")
        if not all(isinstance(scope[name], str) and scope[name].strip() for name in ("model_name", "series_name")):
            raise ValueError("invalid model identity")
        _check_series_market(scope["series_name"], scope["market"])
        if scope_key(scope) != key:
            raise ValueError("noncanonical stored scope")
        return scope
    except (ValueError, TypeError) as exc:
        raise KnowledgeScopeError("问题的适用范围记录无效，请先核对") from exc


async def scope_schema_ready(session: AsyncSession) -> bool:
    if "knowledge_scope_ready" not in session.info:
        questions = await session.execute(text("PRAGMA table_info(knowledge_questions)"))
        phrasings = await session.execute(text("PRAGMA table_info(knowledge_question_phrasings)"))
        session.info["knowledge_scope_ready"] = all(
            "scope_key" in {row[1] for row in rows} for rows in (questions, phrasings)
        )
    return session.info["knowledge_scope_ready"]


async def scope_expression(session: AsyncSession, alias: str = "") -> str:
    return (f"{alias}." if alias else "") + "scope_key" if await scope_schema_ready(session) else "''"


async def compatible_scope_keys(session: AsyncSession, scope: dict, *, overlap: bool = False) -> list[str]:
    """Read neutral queries across valid historical countries without changing raw keys.

    Explicit-country reads remain exact. Mutation checks also include neutral
    owners because their applicability overlaps every country in that market.
    """
    key = scope_key(scope)
    keys = {key}
    rows = await session.execute(text("SELECT DISTINCT scope_key FROM knowledge_questions WHERE scope_key != ''"))
    for row in rows:
        try:
            candidate = stored_scope(row.scope_key)
        except KnowledgeScopeError:
            continue
        if not candidate:
            continue
        if is_general_scope(candidate) or is_general_scope(scope):
            compatible = scopes_overlap(candidate, scope) if overlap else (
                is_general_scope(candidate) and general_scope_covers(candidate, scope))
        else:
            compatible = all(candidate[name] == scope[name] for name in STORED_FIELDS - {"country"}) and (
                scope["country"] is None or candidate["country"] == scope["country"]
                or (overlap and candidate["country"] is None)
            )
        if compatible:
            keys.add(row.scope_key)
    return sorted(keys)


async def resolve_query_scope(session: AsyncSession, supplied: dict | None) -> dict | None:
    if missing_scope_fields(supplied):
        return None
    if not await scope_schema_ready(session):
        raise KnowledgeScopeUnavailable("查询范围尚未迁移；请先演练并执行知识库范围迁移")
    values = _normalized_values(supplied or {})
    model_id = values["product_model_id"]
    row = (await session.execute(text(
        "SELECT p.id, p.name, s.name AS series_name FROM product_models p "
        "JOIN product_series s ON s.id=p.series_id WHERE p.id=:id"
    ), {"id": model_id})).one_or_none()
    if row is None:
        raise KnowledgeScopeError("所选完整机型不存在")
    _check_series_market(row.series_name, values["market"])
    return {**values, "model_name": row.name, "series_name": row.series_name}


async def resolve_search_scope(session: AsyncSession, supplied: dict | None) -> dict:
    scope = {key: value for key, value in (supplied or {}).items() if value}
    model_id = scope.get('product_model_id')
    if model_id:
        row = (await session.execute(text('''
            SELECT p.name, s.name AS series_name FROM product_models p
            JOIN product_series s ON s.id=p.series_id WHERE p.id=:id
        '''), {'id': model_id})).one_or_none()
        if row is None:
            raise KnowledgeScopeError('所选完整机型不存在')
        market = {'china': 'domestic', 'oversea': 'overseas'}.get(row.series_name.rsplit('-', 1)[-1].casefold())
        if market is None or scope.get('market', market) != market:
            raise KnowledgeScopeError('所选机型的正式系列与查询市场不一致或尚未明确')
        scope.update(market=market, model_name=row.name, series_name=row.series_name)
    version = scope.get('software_version')
    if version:
        version = unicodedata.normalize('NFKC', version).strip()
        if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}', version):
            raise KnowledgeScopeError('请填写明确的软件版本，或留空查询各版本')
        scope['software_version'] = '.'.join(str(int(part)) for part in version.split('.'))
    country = scope.get('country')
    if country:
        country = country.strip().upper()
        if not re.fullmatch(r'[A-Z]{2}', country) or (scope.get('market') and (country == 'CN') != (scope['market'] == 'domestic')):
            raise KnowledgeScopeError('国家须为两位国家代码且与市场一致')
        scope['country'] = country
    return scope


def mentioned_markets(question: str) -> set[str]:
    query = unicodedata.normalize("NFKC", question).casefold()
    if re.search(r"国内外|所有市场|各市场", query):
        return {"domestic", "overseas"}
    return {market for market, pattern in (
        ("domestic", r"国内|中国区|\bchina\b"),
        ("overseas", r"海外|国外|\boverseas?\b"),
    ) if re.search(pattern, query)}


async def infer_question_scope(session: AsyncSession, question: str, supplied: dict | None, *, for_entry: bool = False) -> dict:
    scope = {key: value for key, value in (supplied or {}).items() if value}
    query = unicodedata.normalize("NFKC", question).casefold()
    market_text = re.sub(r"国内\s*(?:(?:和|及|与|/|、)\s*)?(?:国?外|海外)(?:市场)?(?:均|都|通用|适用)?|所有市场|各市场", "", query) if for_entry else query
    markets = mentioned_markets(market_text)
    versions = set(re.findall(r"(?<![\d.])\d+(?:\.\d+){2,3}(?![\d.])", query))
    if for_entry:
        versions.update(re.findall(r"(?:软件版本|版本|\bver\s*|\bv)\s*(\d+\.\d+)(?![\d.])", query))
        if len(markets) > 1 or len(versions) > 1:
            raise KnowledgeScopeError("问题里有多个市场或版本限定，请拆成不同问答，或明确写出通用范围")
    if len(markets) == 1:
        if scope.get("market") and scope["market"] not in markets:
            raise KnowledgeScopeError("问题中的市场与所选市场不同，请核对查询范围")
        scope.setdefault("market", next(iter(markets)))
    if len(versions) == 1:
        if scope.get("software_version") and scope["software_version"] not in versions:
            raise KnowledgeScopeError("问题中的软件版本与所选版本不同，请核对查询范围")
        scope.setdefault("software_version", next(iter(versions)))
    records = (await session.execute(text("""
        SELECT p.id,p.name,s.name AS series_name FROM product_models p
        JOIN product_series s ON s.id=p.series_id
    """))).mappings().all()
    matched = []
    located = []
    for model in records:
        market = {"china": "domestic", "oversea": "overseas"}.get(model["series_name"].rsplit("-", 1)[-1].casefold())
        if not market or (not for_entry and scope.get("market", market) != market):
            continue
        if not for_entry and scope.get("product_model_id") == model["id"]:
            scope.setdefault("market", market)
        name = unicodedata.normalize("NFKC", model["name"]).strip().casefold()
        parts = re.split(r"\s+", name)
        pattern = r"\s*".join(map(re.escape, parts))
        short = re.fullmatch(r"vinno\s*(\d[\w-]*)", name)
        if short:
            pattern = rf"(?:{pattern}|v{re.escape(short[1])})"
        matches = list(re.finditer(rf"(?<![a-z0-9_]){pattern}(?![a-z0-9_])", query))
        if matches:
            matched.append((len(name), model["id"], market))
            if for_entry:
                located.extend((match.span(), model, market) for match in matches)
    if for_entry:
        distinct = [
            (model, market) for span, model, market in located
            if not any(other != span and other[0] <= span[0] and other[1] >= span[1]
                       for other, _, _ in located)
        ]
        names = {_model_key(model["name"]) for model, _ in distinct}
        if len(names) > 1:
            raise KnowledgeScopeError("问题里有多个完整机型，请按机型分别录入")
        if not names and re.search(r"(?<![a-z0-9])(?:vinno\s*\d+|v\d+[a-z]*)(?![a-z0-9])", query):
            raise KnowledgeScopeError("未识别出问题中的机型，请使用目录里的完整机型名称")
        if distinct:
            applicable = {model['id']: model for model, market in distinct if market == scope.get("market")}
            if scope.get("market"):
                if len(applicable) != 1:
                    raise KnowledgeScopeError("该市场下的机型无法唯一确定，请核对完整机型")
                model = next(iter(applicable.values()))
                scope.update(product_model_id=model["id"], model_name=model["name"], series_name=model["series_name"])
            else:
                scope["model_name"] = min(model["name"] for model, _ in distinct)
        return scope
    if matched:
        maximum = max(match[0] for match in matched)
        best = [match for match in matched if match[0] == maximum]
        selected = scope.get("product_model_id")
        if selected and selected not in {match[1] for match in best}:
            raise KnowledgeScopeError("问题中的机型与所选机型不同，请核对查询范围")
        if not selected and len(best) == 1:
            _, scope["product_model_id"], market = best[0]
            scope.setdefault("market", market)
        elif not selected:
            names = {model['name'] for model in records if model['id'] in {match[1] for match in best}}
            if len(names) == 1:
                scope['model_name'] = names.pop()
    return scope


async def infer_maintenance_scope(session: AsyncSession, question: str) -> dict:
    if not await scope_schema_ready(session):
        raise KnowledgeScopeUnavailable("请先迁移知识库范围结构")
    inferred = await infer_question_scope(session, question, None, for_entry=True)
    if not missing_scope_fields(inferred):
        return await resolve_query_scope(session, inferred)
    version = inferred.get("software_version")
    if version:
        inferred["software_version"] = ".".join(str(int(part)) for part in version.split("."))
    scope = {name: inferred.get(name) for name in STORED_FIELDS}
    scope["applicability"] = "general"
    _validate_general_scope(scope)
    return scope


def _normalized_values(values: dict) -> dict:
    country = (unicodedata.normalize("NFKC", str(values["country"])).strip().upper()
               if values.get("country") is not None else None)
    market = values["market"]
    version = unicodedata.normalize("NFKC", str(values["software_version"])).strip()
    model_id = values["product_model_id"]
    if country is not None and not re.fullmatch(r"[A-Z]{2}", country):
        raise KnowledgeScopeError("国家须填写两位国家代码，如CN、DE")
    if market not in {"domestic", "overseas"}:
        raise KnowledgeScopeError("请选择国内或海外市场")
    if country is not None and ((country == "CN") != (market == "domestic")):
        raise KnowledgeScopeError("国家与国内/海外范围不一致")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}", version) or len(version) > 80:
        raise KnowledgeScopeError("请填写明确的软件版本，不支持通配符或版本范围")
    version = ".".join(str(int(part)) for part in version.split("."))
    if not isinstance(model_id, int) or isinstance(model_id, bool) or model_id <= 0:
        raise KnowledgeScopeError("请选择有效的完整机型")
    return {"country": country, "market": market, "product_model_id": model_id,
            "software_version": version}


def _check_series_market(series_name: str, market: str) -> None:
    suffix = series_name.rsplit("-", 1)[-1].casefold()
    if {"china": "domestic", "oversea": "overseas"}.get(suffix) != market:
        raise KnowledgeScopeError("所选机型的正式系列与查询市场不一致或尚未明确")


def document_matches_scope(document, scope: dict) -> bool:
    """Only explicit complete model and software metadata qualify in this first increment.

    A generic series label or a manual revision such as R10 is not a software
    applicability declaration. Those sources await explicit scope registration.
    """
    return (scope["country"] is None or document["country"] == scope["country"]) and all(document[name] == scope[field] for name, field in (
        ("market", "market"),
        ("product_series", "model_name"), ("version", "software_version"),
    ))


async def document_model_identity_unique(session: AsyncSession, scope: dict) -> bool:
    """Legacy document model labels cannot distinguish same-name series identities."""
    rows = await session.execute(text(
        "SELECT p.id, s.name AS series_name FROM product_models p "
        "JOIN product_series s ON s.id=p.series_id WHERE p.name=:name"
    ), {"name": scope["model_name"]})
    matches = [row.id for row in rows if {
        "china": "domestic", "oversea": "overseas"
    }.get(row.series_name.rsplit("-", 1)[-1].casefold()) == scope["market"]]
    return matches == [scope["product_model_id"]]
