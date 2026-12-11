"""Read-only comparison of released overseas relations and controlled CE evidence."""

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.controlled_material_import import CONTROLLED_MATERIALS_ROOT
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


class ComparisonEvidence(BaseModel):
    model_name: str
    source_document_id: int | None = None
    snapshot_id: int | None = None
    source_refs: list[str] = Field(default_factory=list)
    ce_page: int | None = None


class ComparisonRow(BaseModel):
    model_name: str
    probe_model: str
    status: Literal["both", "left_only", "right_only", "unpaired"]
    left: ComparisonEvidence | None = None
    right: ComparisonEvidence | None = None


class OverseasRegistrationComparison(BaseModel):
    left_available: bool
    right_available: bool
    ce_title: str | None = None
    rows: list[ComparisonRow]


_ACTIVE_RELATIONS = """
    FROM overseas_registration_relations relation
    JOIN overseas_registration_snapshots snapshot
      ON snapshot.id = relation.snapshot_id AND snapshot.status = 'active'
"""


async def list_overseas_model_options(session: AsyncSession, *, include_ce: bool) -> list[RegistrationModelOption]:
    result = await session.execute(text(f"""
        SELECT relation.country_code, relation.normalized_model AS model_key, MIN(relation.model_name) AS model_name
        {_ACTIVE_RELATIONS}
        GROUP BY relation.country_code, relation.normalized_model
        ORDER BY relation.normalized_model, relation.country_code
    """))
    options = [
        RegistrationModelOption(**row, comparison_key=comparison_model_key(row["model_name"]))
        for row in result.mappings()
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
        text(f"""
            SELECT relation.country_code, relation.model_name, relation.probe_model, relation.normalized_probe,
                   relation.source_ref, snapshot.source_document_id, snapshot.id AS snapshot_id
            {_ACTIVE_RELATIONS}
            WHERE relation.country_code IN :countries AND relation.country_code != 'CE'
            ORDER BY relation.id
        """).bindparams(bindparam("countries", expanding=True)),
        {"countries": [left, right]},
    )
    pairs = {left: {}, right: {}}
    models = {left: set(), right: set()}
    probe_names = {}
    for row in result.mappings():
        country, model_name = row["country_code"], row["model_name"]
        model_key = comparison_model_key(model_name)
        models[country].add(model_key)
        pair = (model_key, row["normalized_probe"])
        probe_names.setdefault(pair, row["probe_model"])
        evidence = pairs[country].setdefault(pair, ComparisonEvidence(
            model_name=model_name, source_document_id=row["source_document_id"], snapshot_id=row["snapshot_id"],
        ))
        if row["source_ref"] and row["source_ref"] not in evidence.source_refs:
            evidence.source_refs.append(row["source_ref"])

    selected = set(model_keys)
    if reference:
        # Start from the selected country's recorded models when the user hasn't chosen any.
        other = right if left == "CE" else left
        for group in reference[0].groups:
            for name, page in group.model_pages.items():
                key = comparison_model_key(name)
                models["CE"].add(key)
                if key not in (selected or models[other]):
                    continue
                refs = [f"机型第 {page} 页", f"探头第 {'、'.join(map(str, group.probe_pages))} 页"]
                evidence = ComparisonEvidence(model_name=name, source_refs=refs, ce_page=group.probe_pages[0])
                for probe in group.probes:
                    pair = (key, normalize_business_name(probe).casefold())
                    pairs["CE"][pair] = evidence
                    probe_names.setdefault(pair, probe)

    left_pairs, right_pairs = pairs[left], pairs[right]
    search = normalize_business_name(query).casefold()
    rows = []
    for pair in sorted(left_pairs.keys() | right_pairs.keys()):
        model_key, _ = pair
        if selected and model_key not in selected:
            continue
        a, b = left_pairs.get(pair), right_pairs.get(pair)
        model_name = (b or a).model_name
        probe = probe_names[pair]
        if search and not any(search in name.casefold() for name in (model_name, probe, model_key)):
            continue
        if model_key not in models[left] or model_key not in models[right]:
            status = "unpaired"
        elif a and b:
            status = "both"
        else:
            status = "left_only" if a else "right_only"
        rows.append(ComparisonRow(model_name=model_name, probe_model=probe, left=a, right=b, status=status))
    return OverseasRegistrationComparison(
        left_available=bool(models[left]), right_available=bool(models[right]),
        ce_title=reference[0].title if reference else None, rows=rows,
    )
