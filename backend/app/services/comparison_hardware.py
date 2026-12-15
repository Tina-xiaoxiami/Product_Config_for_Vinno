"""Historical, model-scoped hardware identities for document matching."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import text

from app.services.comparison_descriptions import item_codes
from app.services.knowledge_parameters import USABLE_SELECTIONS, _snapshot
from app.services.knowledge_runtime import series_market


def _version(value: str | None) -> str:
    value = (value or "").strip().casefold()
    value = re.sub(r"^(?:version|ver\.?|版本)\s*", "", value)
    value = re.sub(r"[-_\s]*(?:正式版|正式|发布版|release)$", "", value)
    return value


def _field_ipn(field: str) -> str:
    return field.removeprefix("ipn:").strip()


@dataclass(frozen=True)
class _Scope:
    model: str
    market: str | None
    version: str
    owners: dict[str, frozenset[str]]


class HardwareScopes:
    """Answer code collisions from immutable snapshots, never live items."""

    def __init__(self, scopes: list[_Scope]):
        self._scopes = tuple(scopes)

    def ambiguous(
        self,
        model_name: str,
        market: str | None,
        doc_version: str | None,
        field: str,
        codes: set[str],
    ) -> set[str]:
        wanted_codes = {code.upper() for code in codes}
        if not wanted_codes:
            return set()
        candidates = [scope for scope in self._scopes if scope.model == model_name]
        market_candidates = [scope for scope in candidates if market and scope.market == market]
        # If the requested market cannot distinguish duplicate model names,
        # merging all markets is safer than borrowing one market's generation.
        if market_candidates:
            candidates = market_candidates

        version = _version(doc_version)
        exact = [scope for scope in candidates if version and scope.version == version]
        selected = exact if len(exact) == 1 else candidates
        current_ipn = _field_ipn(field)
        conflicts = set()
        for scope in selected:
            for code in wanted_codes:
                owners = scope.owners.get(code, frozenset())
                if any(owner != current_ipn for owner in owners):
                    conflicts.add(code)
        return conflicts


async def load_hardware_scopes(db, members, parents, *, snapshots=None) -> HardwareScopes:
    """Load selected members' complete published snapshot history."""
    if snapshots is None:
        series_ids = sorted({int(member.series_id) for member in members})
        if not series_ids:
            return HardwareScopes([])
        placeholders = ",".join(f":series_{index}" for index in range(len(series_ids)))
        params = {f"series_{index}": series_id for index, series_id in enumerate(series_ids)}
        version_ids = (await db.execute(text(
            f"SELECT id FROM config_versions WHERE series_id IN ({placeholders}) ORDER BY id"
        ), params)).scalars().all()
        snapshots = [await _snapshot(db, int(version_id)) for version_id in version_ids]
    selected = {(int(member.series_id), int(member.id)): member.name for member in members}
    scopes: list[_Scope] = []
    for metadata, snapshot in snapshots:
        market = series_market(parents.get(metadata["series_id"], metadata["series"]))
        for model in snapshot["models"]:
            identity = (metadata["series_id"], int(model["id"]))
            model_name = selected.get(identity)
            if model_name is None:
                continue
            owners: dict[str, set[str]] = defaultdict(set)
            for item in snapshot.get("items", []):
                value = item.get("values", {}).get(str(model["id"]), {})
                if str(value.get("selection_config") or "").strip() not in USABLE_SELECTIONS:
                    continue
                ipn = str(item.get("ipn") or "").strip()
                if not ipn:
                    continue
                names = [str(item.get(key) or "") for key in ("en_desc", "zh_desc")]
                for code in item_codes(names, str(item.get("category") or "")):
                    owners[code.upper()].add(ipn)
            scopes.append(_Scope(model_name, market, _version(metadata["version_number"]),
                                 {code: frozenset(ipns) for code, ipns in owners.items()}))
    return HardwareScopes(scopes)
