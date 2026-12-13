"""Read-only comparison of released overseas relations and controlled CE evidence."""

import asyncio
import hashlib
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.registration import OverseasCeRegistrationRelationItem, OverseasRegistrationRelationList
from app.services.controlled_material_import import CONTROLLED_MATERIALS_ROOT
from app.services.overseas_registration_tracking import (
    ACTIVE_OVERSEAS_SCOPE,
    SNAPSHOT_OVERSEAS_SCOPE,
    new_address_scope_json,
)
from app.services.registration_rules import normalize_business_name


CE_REFERENCE_DIR = CONTROLLED_MATERIALS_ROOT / "注册跟踪表"
CE_INDEX_NAME = "CE注册范围对比基准.json"


class CEModelGroup(BaseModel):
    model_pages: dict[str, int]
    probe_pages: list[int] = Field(min_length=1)
    probes: list[str]


class CEReference(BaseModel):
    source_file: str
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    title: str
    date: str
    groups: list[CEModelGroup] = Field(min_length=1)


def load_ce_reference() -> tuple[CEReference, Path] | None:
    index = CE_REFERENCE_DIR / CE_INDEX_NAME
    if not index.is_file():
        return None
    reference = CEReference.model_validate_json(index.read_bytes())
    source = CE_REFERENCE_DIR / reference.source_file
    if (source.name != reference.source_file or source.suffix.lower() != ".pdf"
            or source.resolve().parent != CE_REFERENCE_DIR.resolve() or not source.is_file()):
        raise ValueError("CE 基准原件不可用")
    with source.open("rb") as document:
        if hashlib.file_digest(document, "sha256").hexdigest() != reference.source_sha256:
            raise ValueError("CE 基准原件与核对记录的版本不一致")
    seen = set()
    for group in reference.groups:
        if not group.model_pages or any(page < 1 for page in [*group.model_pages.values(), *group.probe_pages]):
            raise ValueError("CE 基准原件页码无效")
        for name in group.model_pages:
            key = comparison_model_key(name)
            if not key or key in seen:
                raise ValueError("CE 基准型号重复或为空")
            seen.add(key)
    return reference, source


def comparison_model_key(name: str) -> str:
    # Market sheets omit the manufacturer prefix. Retain the model's suffix and punctuation.
    return normalize_business_name(name).casefold().removeprefix("vinno ")


class RegistrationModelOption(BaseModel):
    country_code: str
    model_name: str
    model_key: str
    comparison_key: str
    tracking_scope_status: str | None = None


class ComparisonEvidence(BaseModel):
    model_name: str
    source_document_id: int | None = None
    snapshot_id: int | None = None
    source_refs: list[str] = Field(default_factory=list)
    ce_page: int | None = None
    registration_status: str | None = None
    tracking_scope_status: str | None = None


def ce_scope_entries(reference: CEReference):
    for group in reference.groups:
        probe_pages = "、".join(map(str, group.probe_pages))
        for name, page in group.model_pages.items():
            yield group.probes, ComparisonEvidence(
                model_name=name,
                source_refs=[f"机型第 {page} 页", f"探头第 {probe_pages} 页"],
                ce_page=group.probe_pages[0],
            )


def list_ce_registration_relations(
    *, query: str | None, model_keys: list[str], skip: int, limit: int,
) -> OverseasRegistrationRelationList | None:
    loaded = load_ce_reference()
    if not loaded:
        return None
    reference, _ = loaded
    selected = set(model_keys)
    search = normalize_business_name(query).casefold()
    matches = []
    for probes, evidence in ce_scope_entries(reference):
        model_key = normalize_business_name(evidence.model_name).casefold()
        if selected and model_key not in selected:
            continue
        by_probe = {normalize_business_name(probe).casefold(): probe for probe in probes}
        matches.extend(
            (model_key, probe_key, probe, evidence)
            for probe_key, probe in by_probe.items()
            if search in model_key or search in probe_key
        )
    return OverseasRegistrationRelationList(
        items=[
            OverseasCeRegistrationRelationItem(
                id=f"ce:{model_key}:{probe_key}", model_name=evidence.model_name, probe_model=probe,
                snapshot_date=reference.date, source_ref=" · ".join(evidence.source_refs),
                ce_page=evidence.ce_page,
            )
            for model_key, probe_key, probe, evidence in matches[skip : skip + limit]
        ],
        total=len(matches), skip=skip, limit=limit,
    )


class ComparisonRow(BaseModel):
    model_name: str
    probe_model: str
    status: Literal["both", "left_only", "right_only", "unpaired", "scope_only"]
    left: ComparisonEvidence | None = None
    right: ComparisonEvidence | None = None


class OverseasRegistrationComparison(BaseModel):
    left_available: bool
    right_available: bool
    ce_title: str | None = None
    rows: list[ComparisonRow]


SnapshotChange = Literal["added", "removed", "unchanged"]


class SnapshotComparisonRow(BaseModel):
    country_code: str
    model_key: str
    model_name: str
    probe_key: str
    probe_model: str
    tracking_scope_status: str | None = None
    change: SnapshotChange
    baseline_ref: str | None = None
    target_ref: str | None = None


class OverseasSnapshotComparison(BaseModel):
    rows: list[SnapshotComparisonRow]
    counts: dict[SnapshotChange, int]
    total: int


class SnapshotComparisonModel(BaseModel):
    key: str
    name: str


class SnapshotComparisonProbeGroup(BaseModel):
    change: SnapshotChange
    tracking_scope_status: str | None = None
    probes: list[str]


class SnapshotComparisonGroup(BaseModel):
    country_code: str
    models: list[SnapshotComparisonModel]
    probe_groups: list[SnapshotComparisonProbeGroup]


class GroupedOverseasSnapshotComparison(BaseModel):
    rows: list[SnapshotComparisonGroup]
    counts: dict[SnapshotChange, int]
    total: int


def group_snapshot_comparison(
    rows: Iterable[Mapping], *, change: SnapshotChange | None, skip: int, limit: int,
) -> GroupedOverseasSnapshotComparison:
    counts: dict[SnapshotChange, int] = {"added": 0, "removed": 0, "unchanged": 0}
    visible_changes = {change} if change else {"added", "removed"}
    models = {}
    for row in rows:
        state = row["change"]
        counts[state] += 1
        if state not in visible_changes:
            continue
        model = models.setdefault((row["country_code"], row["model_key"]), (row["model_name"], {}))
        model[1][(state, row["tracking_scope_status"] or "", row["probe_key"])] = row["probe_model"]

    groups = {}
    for (country, model_key), (name, probes) in models.items():
        signature = tuple(sorted(probes))
        key = (country, signature)
        if key not in groups:
            probe_groups = {}
            for state, scope, probe_key in signature:
                probe_groups.setdefault((state, scope), []).append(probes[state, scope, probe_key])
            groups[key] = SnapshotComparisonGroup(
                country_code=country, models=[],
                probe_groups=[
                    SnapshotComparisonProbeGroup(change=state, tracking_scope_status=scope or None, probes=names)
                    for (state, scope), names in probe_groups.items()
                ],
            )
        groups[key].models.append(SnapshotComparisonModel(key=model_key, name=name))
    return GroupedOverseasSnapshotComparison(
        rows=list(groups.values())[skip : skip + limit], counts=counts, total=len(groups),
    )


async def list_snapshot_comparison_models(
    session: AsyncSession, snapshot_ids: tuple[int, int],
) -> list[RegistrationModelOption]:
    result = await session.execute(text(SNAPSHOT_OVERSEAS_SCOPE + """
        SELECT country_code, normalized_model AS model_key, MIN(model_name) AS model_name,
               MAX(tracking_scope_status) AS tracking_scope_status
        FROM overseas_scope
        GROUP BY country_code, normalized_model
        ORDER BY normalized_model, country_code
    """), {
        "baseline_id": snapshot_ids[0],
        "target_id": snapshot_ids[1],
        "new_address_rows": await new_address_scope_json(session, snapshot_ids=snapshot_ids),
    })
    return [
        RegistrationModelOption(**row, comparison_key=comparison_model_key(row["model_name"]))
        for row in result.mappings()
    ]


async def compare_overseas_snapshots(
    session: AsyncSession,
    *,
    snapshot_ids: tuple[int, int],
    country_code: str | None,
    model_keys: list[str],
    change: SnapshotChange | None,
    skip: int,
    limit: int,
    grouped: bool = False,
    country_keys: list[str] | None = None,
) -> OverseasSnapshotComparison | GroupedOverseasSnapshotComparison:
    # Align exact normalized combinations across releases, independent of source row or address metadata.
    comparison = SNAPSHOT_OVERSEAS_SCOPE + """,
    changes AS (
        SELECT country_code, normalized_model AS model_key, normalized_probe AS probe_key,
               COALESCE(MIN(CASE WHEN snapshot_id = :target_id THEN model_name END), MIN(model_name)) AS model_name,
               COALESCE(MIN(CASE WHEN snapshot_id = :target_id THEN probe_model END), MIN(probe_model)) AS probe_model,
               tracking_scope_status,
               MIN(CASE WHEN snapshot_id = :baseline_id THEN NULLIF(source_ref, '') END) AS baseline_ref,
               MIN(CASE WHEN snapshot_id = :target_id THEN NULLIF(source_ref, '') END) AS target_ref,
               CASE WHEN COUNT(DISTINCT snapshot_id) = 2 THEN 'unchanged'
                    WHEN MIN(snapshot_id) = :target_id THEN 'added' ELSE 'removed' END AS change
        FROM overseas_scope
        WHERE (:country_code IS NULL OR country_code = :country_code)
          AND (:country_keys = '[]' OR country_code IN (SELECT value FROM json_each(:country_keys)))
          AND (:model_keys = '[]' OR normalized_model IN (SELECT value FROM json_each(:model_keys)))
        GROUP BY country_code, normalized_model, normalized_probe, tracking_scope_status
    )
    """
    params = {
        "baseline_id": snapshot_ids[0],
        "target_id": snapshot_ids[1],
        "country_code": country_code,
        "country_keys": json.dumps(country_keys or []),
        "model_keys": json.dumps(model_keys),
        "new_address_rows": await new_address_scope_json(
            session, (country_code,) if country_code else tuple(country_keys or ()) or None,
            snapshot_ids=snapshot_ids,
        ),
    }
    if grouped:
        result = await session.execute(text(comparison + """
            SELECT country_code, model_key, model_name, probe_key, probe_model, tracking_scope_status, change
            FROM changes ORDER BY country_code, model_key, probe_key, tracking_scope_status
        """), params)
        return group_snapshot_comparison(result.mappings(), change=change, skip=skip, limit=limit)

    totals = await session.execute(text(comparison + """
        SELECT change, COUNT(*) AS count FROM changes GROUP BY change
    """), params)
    counts: dict[SnapshotChange, int] = {"added": 0, "removed": 0, "unchanged": 0}
    counts.update(dict(totals.tuples().all()))
    rows = await session.execute(text(comparison + """
        SELECT * FROM changes
        WHERE (:change IS NULL AND change != 'unchanged') OR change = :change
        ORDER BY country_code, model_key, probe_key, tracking_scope_status
        LIMIT :limit OFFSET :skip
    """), {**params, "change": change, "limit": limit, "skip": skip})
    return OverseasSnapshotComparison(
        rows=[SnapshotComparisonRow(**row) for row in rows.mappings()],
        counts=counts,
        total=counts[change] if change else counts["added"] + counts["removed"],
    )


async def list_overseas_model_options(session: AsyncSession, *, include_ce: bool) -> list[RegistrationModelOption]:
    result = await session.execute(
        text(ACTIVE_OVERSEAS_SCOPE + """
            SELECT country_code, normalized_model AS model_key, MIN(model_name) AS model_name,
                   MIN(tracking_scope_status) AS tracking_scope_status
            FROM active_scope
            GROUP BY country_code, normalized_model
            ORDER BY normalized_model, country_code
        """),
        {"new_address_rows": await new_address_scope_json(session)},
    )
    options = [
        RegistrationModelOption(**row, comparison_key=comparison_model_key(row["model_name"]))
        for row in result.mappings()
        if not include_ce or row["country_code"] != "CE"
    ]
    reference = await asyncio.to_thread(load_ce_reference) if include_ce else None
    if reference:
        options.extend(
            RegistrationModelOption(
                country_code="CE", model_name=name,
                model_key=normalize_business_name(name).casefold(), comparison_key=comparison_model_key(name),
            )
            for group in reference[0].groups for name in group.model_pages
        )
    return options


async def compare_overseas_registrations(
    session: AsyncSession, *, left: str, right: str, model_keys: list[str], query: str | None,
) -> OverseasRegistrationComparison:
    reference = await asyncio.to_thread(load_ce_reference) if "CE" in (left, right) else None
    result = await session.execute(
        text(ACTIVE_OVERSEAS_SCOPE + """
            SELECT country_code, model_name, probe_model, normalized_probe, registration_status,
                   tracking_scope_status, source_ref, source_document_id, snapshot_id
            FROM active_scope
            WHERE country_code IN :countries AND country_code != 'CE'
            ORDER BY id
        """).bindparams(bindparam("countries", expanding=True)),
        {"countries": [left, right], "new_address_rows": await new_address_scope_json(session, (left, right))},
    )
    pairs = {left: {}, right: {}}
    models = {left: set(), right: set()}
    available = set()
    probe_names = {}
    for row in result.mappings():
        country, model_name = row["country_code"], row["model_name"]
        available.add(country)
        model_key = comparison_model_key(model_name)
        tracking_scope = row["tracking_scope_status"]
        if not tracking_scope:
            models[country].add(model_key)
        pair = (model_key, row["normalized_probe"], tracking_scope or "")
        probe_names.setdefault(pair, row["probe_model"])
        evidence = pairs[country].setdefault(pair, ComparisonEvidence(
            model_name=model_name, source_document_id=row["source_document_id"], snapshot_id=row["snapshot_id"],
            registration_status=row["registration_status"], tracking_scope_status=tracking_scope,
        ))
        for source_ref in (row["source_ref"] or "").split("|"):
            if source_ref and source_ref not in evidence.source_refs:
                evidence.source_refs.append(source_ref)

    selected = set(model_keys)
    if reference:
        available.add("CE")
        # Start from the selected country's recorded models when the user hasn't chosen any.
        other = right if left == "CE" else left
        for probes, evidence in ce_scope_entries(reference[0]):
            key = comparison_model_key(evidence.model_name)
            models["CE"].add(key)
            if key not in (selected or models[other]):
                continue
            for probe in probes:
                pair = (key, normalize_business_name(probe).casefold(), "")
                pairs["CE"][pair] = evidence
                probe_names.setdefault(pair, probe)

    left_pairs, right_pairs = pairs[left], pairs[right]
    search = normalize_business_name(query).casefold()
    rows = []
    for pair in sorted(left_pairs.keys() | right_pairs.keys()):
        model_key, _, tracking_scope = pair
        if selected and model_key not in selected:
            continue
        a, b = left_pairs.get(pair), right_pairs.get(pair)
        model_name = (b or a).model_name
        probe = probe_names[pair]
        if search and not any(search in name.casefold() for name in (model_name, probe, model_key)):
            continue
        if tracking_scope:
            status = "scope_only"
        elif model_key not in models[left] or model_key not in models[right]:
            status = "unpaired"
        elif a and b:
            status = "both"
        else:
            status = "left_only" if a else "right_only"
        rows.append(ComparisonRow(model_name=model_name, probe_model=probe, left=a, right=b, status=status))
    return OverseasRegistrationComparison(
        left_available=left in available, right_available=right in available,
        ce_title=reference[0].title if reference else None, rows=rows,
    )
