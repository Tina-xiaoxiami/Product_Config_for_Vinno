"""Local competitor reads must not record questions, answers or revisions."""
import json
from hashlib import sha256
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from openpyxl import Workbook
from sqlalchemy import text

from app.api.competitor_bridge import router
from app.database import get_db
from app.models.knowledge import KnowledgeDocument, KnowledgePublicFact
from app.services import knowledge_runtime
from app.services.competitor_bridge import BridgeNotFound, battery_comparison
from app.services.knowledge_parameters import ParameterError
from test_knowledge_parameters import client_for


def _measurement_book(tmp_path):
    path = tmp_path / f"{knowledge_runtime.BATTERY_TEST}.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "样例"
    sheet.append(["机型", "模式", "探头", "电池", "放电时长", "功耗"])
    sheet.append(["V10", "B", "探头甲", "V9BAT", "33分钟", "50W"])
    sheet.append([None, "B", "探头乙", "V9BAT", "44分钟"])
    sheet.merge_cells("A2:A3")
    sheet.row_dimensions[3].hidden = True
    sheet.append(["V10", "B", "探头甲", "V8BAT", "66分钟"])
    sheet.append(["V10P", "B", "探头甲", "V9BAT", "77分钟"])
    sheet.append([None, None, "充电时长", "V10", "关机状态下充电", None, "87min"])
    sheet.append([None, None, None, None, "开机状态下充电", None, "2.5 小时"])
    sheet.merge_cells("C6:C7")
    sheet.merge_cells("D6:D7")
    for model, duration in [("其它", "99min"), ("V10", "77min"), (None, "88min"),
                            ("V10", "14V"), ("V10P", "45min"), ("V10+", "49min"), ("V10?", "41min")]:
        sheet.append([None, None, None, model, "开机状态下充电", None, duration])
    sheet.append(["V10+", "B", "探头甲", "V9BAT", "22分钟"])
    sheet.row_dimensions[9].hidden = True
    workbook.save(path)
    return path


def _snapshot(model_id, battery, ipn):
    return json.dumps({"models": [{"id": model_id, "name": "VINNO 10"}], "items": [
        {"ipn": ipn, "zh_desc": battery, "values": {str(model_id): {"selection_config": "X"}}}
    ]})


@pytest.mark.asyncio
async def test_battery_bridge_reuses_verified_original_but_checks_each_market(tmp_path, monkeypatch):
    path = _measurement_book(tmp_path)
    version = sha256(path.read_bytes()).hexdigest()
    verify = AsyncMock(wraps=knowledge_runtime.verified_original)
    monkeypatch.setattr(knowledge_runtime, "verified_original", verify)
    async with client_for(tmp_path) as (_, factory):
        async with factory() as db:
            await db.execute(text("UPDATE product_series SET name='Other-Oversea' WHERE id=2"))
            await db.execute(text("UPDATE product_models SET name='VINNO 10' WHERE id IN (1,3)"))
            await db.execute(text("UPDATE config_versions SET snapshot_data=:data WHERE id=1"),
                             {"data": _snapshot(1, "V8BAT", knowledge_runtime.V8BAT_IPN)})
            await db.execute(text("INSERT INTO config_versions(id,series_id,version_number,snapshot_data) "
                                  "VALUES (2,2,'2.3.4',:data)"), {"data": _snapshot(3, "V9BAT", "1111111")})
            db.add(KnowledgeDocument(id=1, document_type="other", title="样例实测", file_name=path.name,
                                     file_path=str(path), sha256=version, source_status="active"))
            db.add(KnowledgePublicFact(
                fact_key=f"component.excluded:1:{knowledge_runtime.V8BAT_IPN}", market="domestic",
                payload_json=json.dumps({"status": "confirmed", "display_value": "不搭配 V8BAT"}),
            ))
            await db.commit()

        async def read_only():
            async with factory() as db:
                await db.execute(text("PRAGMA query_only=ON"))
                yield db

        app = FastAPI()
        app.include_router(router, prefix="/api/competitor-bridge")
        app.dependency_overrides[get_db] = read_only
        url = "/api/competitor-bridge/battery?name=VINNO+10"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(url)
            assert response.status_code == 200, response.text
            result = response.json()
            verify.assert_awaited_once()
            assert result["model"] == "VINNO 10" and not result["issues"]
            domestic, overseas = result["answers"]
            assert domestic["model"]["market"] == "domestic" and not domestic["rows"]
            assert "不搭配 V8BAT" in domestic["scope_note"] and "待核实" in domestic["scope_note"]
            assert [row["battery"] for row in domestic["historical_rows"]] == ["V9BAT", "V9BAT"]
            assert overseas["model"]["market"] == "overseas" and not overseas["historical_rows"]
            assert overseas["snapshot"]["version_number"] == "2.3.4"
            assert [(r["duration"], r["hidden"]) for r in overseas["rows"]] == [("33分钟", False), ("44分钟", True)]
            assert "50W" in overseas["rows"][0]["conditions"]
            assert [(r["mode"], r["duration"], r["row_number"]) for r in result["charging"]] == [
                ("关机", "87min", 6), ("开机", "2.5 小时", 7),
            ]
            for row in result["charging"] + domestic["historical_rows"] + overseas["rows"]:
                assert row["document_id"] == 1 and row["title"] == "样例实测" and row["sheet"] == "样例"
                assert row["version_id"] == version and row["preview_url"].endswith("version_id=" + version)
            assert (await client.get(url + "P")).status_code == 404
            assert (await client.get(url + "%2B")).status_code == 404
            assert (await client.post(url)).status_code == 405
            path.write_bytes(b"source changed")
            changed = (await client.get(url)).json()
            assert changed["issues"] and not changed["charging"]
            assert not any(r.get("duration") for a in changed["answers"] for r in a["rows"] + a["historical_rows"])


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["VINNO 5", "VINNO 6", "VINNO-8"])
async def test_battery_bridge_requires_exact_unique_active_model_in_market(tmp_path, name):
    snapshot = {"models": [{"id": 1, "name": name}], "items": []}
    async with client_for(tmp_path, snapshot=snapshot) as (_, factory):
        async with factory() as db:
            await db.execute(text("UPDATE product_models SET name=:name WHERE id=1"), {"name": name})
            result = await battery_comparison(db, name)
            assert result["answers"][0]["model"]["id"] == 1
            assert result["issues"] and not result["charging"]
            with pytest.raises(BridgeNotFound):
                await battery_comparison(db, name + "EXP")
            await db.execute(text("UPDATE product_models SET name=:name WHERE id=3"), {"name": name})
            with pytest.raises(ParameterError, match="同一市场"):
                await battery_comparison(db, name)
