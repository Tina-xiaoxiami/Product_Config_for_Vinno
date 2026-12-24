"""The apply-to-models shortcut saves a whole row with one baseline and commit."""
import json

import pytest
from sqlalchemy import event, func, select

from app.models import ConfigDraft, ConfigValue, ConfigVersion, DraftBatch, ProductModel
from test_draft_safety import _draft_harness, _draft_payload, _seed_catalog, _snapshot


@pytest.mark.asyncio
async def test_row_saves_96_fields_in_one_transaction_and_preserves_order(tmp_path):
    client, sessions, engine = await _draft_harness(tmp_path)
    await _seed_catalog(sessions)
    ids = list(range(101, 125))
    fields = ["final_config", "current_config", "selection_config", "rd_status"]
    async with sessions() as db:
        db.add(DraftBatch(id="batch-1", series_id=1, status="draft"))
        for mid in ids:
            db.add(ProductModel(id=mid, series_id=1, name="Same"))
            db.add(ConfigValue(item_id=100, model_id=mid, current_config="X"))
        await db.commit()

    edits = [
        _draft_payload(model_id=mid, field_name=field, new_value=f"{mid}-{field}")
        for mid in reversed(ids) for field in fields
    ]
    commits, selects = [], []
    event.listen(engine.sync_engine, "commit", lambda conn: commits.append(True))

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def count_reads(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("SELECT"):
            selects.append(statement)

    async with client:
        response = await client.post("/api/drafts/draft/row", json=edits)
        assert response.status_code == 200, response.text
        assert len(commits) == 1
        assert len(selects) <= 8
        assert len(response.json()) == 96
        async with sessions() as db:
            drafts = {d.id: d for d in await db.scalars(select(ConfigDraft))}
            assert len(drafts) == 96
            for saved, edit in zip(response.json(), edits):
                draft = drafts[saved["draft_id"]]
                assert (draft.model_id, draft.field_name) == (edit["model_id"], edit["field_name"])
                assert draft.old_value == ("X" if draft.field_name == "current_config" else None)
            batch = await db.get(DraftBatch, "batch-1")
            assert batch.total_count == batch.update_count == 96
        repeated = await client.post("/api/drafts/draft/row", json=edits)
        assert [r["draft_id"] for r in response.json()] == [r["draft_id"] for r in repeated.json()]
        undo = [{**e, "new_value": "X" if e["field_name"] == "current_config" else None} for e in edits]
        restored = await client.post("/api/drafts/draft/row", json=undo)
        assert all(r["removed"] for r in restored.json())
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0
        assert (await db.get(DraftBatch, "batch-1")).total_count == 0
        values = (await db.scalars(select(ConfigValue))).all()
        assert len(values) == 24
        assert all(v.current_config == "X" and v.final_config is None for v in values)
    await engine.dispose()


@pytest.mark.asyncio
async def test_invalid_target_never_partially_saves_the_row(tmp_path):
    client, sessions, engine = await _draft_harness(tmp_path)
    await _seed_catalog(sessions)
    async with sessions() as db:
        db.add(DraftBatch(id="batch-1", series_id=1, status="draft"))
        await db.commit()
    async with client:
        for invalid in [
            {}, {"model_id": 20}, {"model_id": 12}, {"item_id": 101},
            {"model_id": 11, "series_id": 2}, {"batch_id": "other"}, {"field_name": None},
        ]:
            response = await client.post("/api/drafts/draft/row", json=[
                _draft_payload(), _draft_payload(**invalid),
            ])
            assert response.status_code == 400, response.text
        assert (await client.post("/api/drafts/draft/row", json=[])).status_code == 422
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0
        assert await db.scalar(select(func.count()).select_from(ConfigValue)) == 0
    await engine.dispose()


@pytest.mark.asyncio
async def test_missing_working_row_uses_snapshot_for_all_fields(tmp_path):
    client, sessions, engine = await _draft_harness(tmp_path)
    await _seed_catalog(sessions)
    snapshot = _snapshot()
    snapshot["items"][0]["values"]["10"]["final_config"] = "X"
    async with sessions() as db:
        db.add(DraftBatch(id="batch-1", series_id=1, status="draft"))
        db.add(ConfigVersion(series_id=1, version_number="1", snapshot_data=json.dumps(snapshot)))
        await db.commit()
    async with client:
        response = await client.post("/api/drafts/draft/row", json=[
            _draft_payload(new_value="updated"),
            _draft_payload(field_name="final_config", new_value="X"),
        ])
        assert response.status_code == 200, response.text
        assert response.json()[1]["unchanged"]
    async with sessions() as db:
        draft = (await db.scalars(select(ConfigDraft))).one()
        assert draft.old_value == "baseline-cpu"
        value = (await db.scalars(select(ConfigValue))).one()
        assert (value.final_config, value.current_config) == ("X", "updated")
    await engine.dispose()
