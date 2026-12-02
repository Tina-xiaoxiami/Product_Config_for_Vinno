"""Hardware ambiguity is derived only from selected frozen model history."""
import json

import pytest
from sqlalchemy import text

from app.services.comparison_hardware import load_hardware_scopes
from test_knowledge_parameters import client_for


def _snapshot(model_id, model_name, entries):
    return {
        "models": [{"id": model_id, "name": model_name}],
        "items": [
            {"id": index, "ipn": ipn, "category": "Probes", "en_desc": code,
             "values": {str(model_id): {"selection_config": selection}}}
            for index, (ipn, code, selection) in enumerate(entries, 100)
        ],
    }


@pytest.mark.asyncio
async def test_exact_version_uses_only_that_generation_and_fallback_uses_history(tmp_path):
    async with client_for(tmp_path) as (_, factory):
        async with factory() as db:
            await db.execute(text("UPDATE product_models SET name='VINNO 6' WHERE id=1"))
            old = _snapshot(1, "VINNO 6", [("old-ipn", "X4-12L", "X")])
            new = _snapshot(1, "VINNO 6", [("new-ipn", "X4-12L", "X")])
            await db.execute(text("UPDATE config_versions SET version_number='1.0',snapshot_data=:s WHERE id=1"),
                             {"s": json.dumps(old)})
            await db.execute(text("INSERT INTO config_versions(series_id,version_number,snapshot_data) VALUES (1,'2.0',:s)"),
                             {"s": json.dumps(new)})
            await db.commit()
            member = (await db.execute(text("SELECT id,series_id,name FROM product_models WHERE id=1"))).mappings().one()
            member = type("Member", (), dict(member))()
            scopes = await load_hardware_scopes(db, [member], {1: "Before2023-China"})
            assert scopes.ambiguous("VINNO 6", "domestic", "2.0", "ipn:new-ipn", {"X4-12L"}) == set()
            assert scopes.ambiguous("VINNO 6", "domestic", "1.0", "ipn:new-ipn", {"X4-12L"}) == {"X4-12L"}
            assert scopes.ambiguous("VINNO 6", "domestic", "R10", "ipn:new-ipn", {"X4-12L"}) == {"X4-12L"}


@pytest.mark.asyncio
async def test_ignores_unselected_series_and_unusable_hardware(tmp_path):
    async with client_for(tmp_path) as (_, factory):
        async with factory() as db:
            selected = _snapshot(1, "VINNO 6", [("new-ipn", "X4-12L", "X"),
                                                  ("blocked-ipn", "X4-12L", "#")])
            other = _snapshot(3, "Other", [("foreign-ipn", "X4-12L", "X")])
            await db.execute(text("UPDATE config_versions SET snapshot_data=:s WHERE id=1"), {"s": json.dumps(selected)})
            await db.execute(text("INSERT INTO config_versions(series_id,version_number,snapshot_data) VALUES (2,'1.0',:s)"),
                             {"s": json.dumps(other)})
            await db.commit()
            row = (await db.execute(text("SELECT id,series_id,name FROM product_models WHERE id=1"))).mappings().one()
            member = type("Member", (), dict(row))()
            scopes = await load_hardware_scopes(db, [member], {1: "Before2023-China", 2: "Other-China"})
            assert scopes.ambiguous("VINNO 6", "domestic", "1.14.80-正式版", "ipn:new-ipn", {"X4-12L"}) == set()


@pytest.mark.asyncio
async def test_unknown_document_market_merges_duplicate_model_markets(tmp_path):
    async with client_for(tmp_path) as (_, factory):
        async with factory() as db:
            await db.execute(text("UPDATE product_models SET name='VINNO 6' WHERE id=3"))
            domestic = _snapshot(1, "VINNO 6", [("new-ipn", "X4-12L", "X")])
            overseas = _snapshot(3, "VINNO 6", [("old-ipn", "X4-12L", "X")])
            await db.execute(text("UPDATE config_versions SET version_number='2.0',snapshot_data=:s WHERE id=1"),
                             {"s": json.dumps(domestic)})
            await db.execute(text("INSERT INTO config_versions(series_id,version_number,snapshot_data) VALUES (2,'2.0',:s)"),
                             {"s": json.dumps(overseas)})
            await db.commit()
            rows = (await db.execute(text(
                "SELECT id,series_id,name FROM product_models WHERE id IN (1,3) ORDER BY id"
            ))).mappings().all()
            members = [type("Member", (), dict(row))() for row in rows]
            scopes = await load_hardware_scopes(
                db, members, {1: "Before2023-China", 2: "Other-Oversea"}
            )
            assert scopes.ambiguous("VINNO 6", "domestic", "2.0", "ipn:new-ipn", {"X4-12L"}) == set()
            assert scopes.ambiguous("VINNO 6", None, "2.0", "ipn:new-ipn", {"X4-12L"}) == {"X4-12L"}
