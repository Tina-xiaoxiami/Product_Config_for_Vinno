"""Read the new-address tracking sheet alongside, and separately from, completed history."""

import json
import re

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.overseas_registration_preview import (
    NEW_ADDRESS_WORKSHEETS,
    evaluate_overseas_row_issues,
    resolve_overseas_row_cells,
)
from app.services.registration_rules import normalize_business_name


OVERSEAS_SCOPE_PATTERN = r"^[A-Z]{2}(?:-NEW)?$"
NEW_ADDRESS_SUFFIX = "-NEW"

# Tracking rows come from the worksheet audit for the same snapshots as the history rows.
def _overseas_scope(name: str, snapshot_condition: str) -> str:
    return f"""
WITH {name} AS (
    SELECT relation.id, relation.country_code, relation.model_name, relation.normalized_model,
           relation.probe_model, relation.normalized_probe, relation.registration_status,
           relation.address_version, relation.source_ref, relation.model_match_status,
           relation.product_model_id, relation.probe_match_status, relation.probe_model_id,
           snapshot.id AS snapshot_id, snapshot.snapshot_date, snapshot.source_document_id,
           'registration_history' AS data_scope, NULL AS tracking_scope_status
    FROM overseas_registration_relations relation
    JOIN overseas_registration_snapshots snapshot
      ON snapshot.id = relation.snapshot_id AND {snapshot_condition}
    UNION ALL
    SELECT -CAST(tracked.key AS INTEGER) - 1, json_extract(tracked.value, '$.country_code'),
           json_extract(tracked.value, '$.model_name'), json_extract(tracked.value, '$.normalized_model'),
           json_extract(tracked.value, '$.probe_model'), json_extract(tracked.value, '$.normalized_probe'),
           'in_progress', 'new', json_extract(tracked.value, '$.source_ref'),
           'tracking_only', NULL, 'tracking_only', NULL,
           snapshot.id, snapshot.snapshot_date, snapshot.source_document_id,
           'registration_tracking', json_extract(tracked.value, '$.tracking_scope_status')
    FROM json_each(:new_address_rows) tracked
    JOIN overseas_registration_snapshots snapshot
      ON snapshot.id = json_extract(tracked.value, '$.snapshot_id') AND {snapshot_condition}
)
"""


_ACTIVE_SNAPSHOT = "snapshot.status = 'active'"
_SELECTED_SNAPSHOTS = "snapshot.id IN (:baseline_id, :target_id)"
ACTIVE_OVERSEAS_SCOPE = _overseas_scope("active_scope", _ACTIVE_SNAPSHOT)
SNAPSHOT_OVERSEAS_SCOPE = _overseas_scope("overseas_scope", _SELECTED_SNAPSHOTS)


async def new_address_scope_json(
    session: AsyncSession,
    scopes: tuple[str, ...] | None = None,
    *,
    snapshot_ids: tuple[int, int] | None = None,
) -> str:
    if scopes is not None and not any(scope.endswith(NEW_ADDRESS_SUFFIX) for scope in scopes):
        return "[]"
    selected = set(scopes or ())
    snapshot_condition = _SELECTED_SNAPSHOTS if snapshot_ids else _ACTIVE_SNAPSHOT
    params: dict[str, object] = {"new_address_sheets": NEW_ADDRESS_WORKSHEETS}
    if snapshot_ids:
        params.update(baseline_id=snapshot_ids[0], target_id=snapshot_ids[1])
    source_rows = (await session.execute(text(f"""
        SELECT item.batch_id, item.source_ref, item.effective_payload_json
        FROM data_review_items item
        JOIN overseas_registration_snapshots snapshot
          ON snapshot.id = item.batch_id AND snapshot.source_document_id = item.document_id AND {snapshot_condition}
        WHERE item.data_type = 'overseas_registration_row'
          AND substr(item.source_ref, 1, instr(item.source_ref, '!') - 1) IN :new_address_sheets
          AND (item.review_status <> 'excluded' OR item.updated_by IS NULL)
          AND json_extract(item.effective_payload_json, '$.registration_status') IN ('new_address_scope', 'in_progress')
        ORDER BY item.id
    """).bindparams(bindparam("new_address_sheets", expanding=True)), params)).mappings().all()
    if not source_rows:
        return "[]"
    series = {
        key: tuple(json.loads(models))
        for key, models in (await session.execute(text(
            "SELECT normalized_source, target_models_json FROM overseas_series_mappings"
        ))).all()
    }

    rows = {}
    for row in source_rows:
        payload = json.loads(row["effective_payload_json"])
        code = payload.get("jurisdiction_code") or ""
        if not re.fullmatch(r"[A-Z]{2}", code):
            continue
        scope = code + NEW_ADDRESS_SUFFIX
        if selected and scope not in selected:
            continue
        model_raw = payload.get("model_raw") or ""
        probe_raw = payload.get("probe_raw") or ""
        parsed = resolve_overseas_row_cells(model_raw, probe_raw, series_mappings=series)
        issues = evaluate_overseas_row_issues(
            jurisdiction_code=code,
            status="in_progress",
            model_raw=parsed.model_text,
            probe_raw=parsed.probe_text,
            models=parsed.models,
            probes=parsed.probes,
            unresolved_rules=parsed.unresolved_rules,
        )
        if set(issues) - {"non_final_status"} or not parsed.model_probes:
            # Keep unresolved scope visible as one original entry, without inventing model–probe pairs.
            entries = [(model_raw, probe_raw, "needs_review")]
        else:
            entries = [
                (model, probe, None if probe else "model_only")
                for model, probes in parsed.model_probes for probe in (probes or ("",))
            ]
        for model, probe, status in entries:
            model_key = normalize_business_name(model).casefold()
            probe_key = normalize_business_name(probe).casefold()
            key = (row["batch_id"], scope, model_key, probe_key, status)
            entry = rows.setdefault(key, {
                "snapshot_id": row["batch_id"], "country_code": scope,
                "model_name": model, "normalized_model": model_key,
                "probe_model": probe, "normalized_probe": probe_key,
                "tracking_scope_status": status, "refs": [],
            })
            if row["source_ref"] not in entry["refs"]:
                entry["refs"].append(row["source_ref"])

    return json.dumps([
        {**{key: value for key, value in row.items() if key != "refs"}, "source_ref": "|".join(row["refs"])}
        for row in rows.values()
    ], ensure_ascii=False)
