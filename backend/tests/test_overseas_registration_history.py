import hashlib
import json
from dataclasses import replace
from pathlib import Path
import sqlite3

import httpx
import openpyxl
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api import registration
from app.database import get_db
from app.models.registration import (
    OverseasRegistrationRelation as OverseasRegistrationRelationModel,
    OverseasRegistrationSnapshot,
    ProductRegistrationModelLink,
)
from app.services.overseas_registration_history import (
    list_overseas_registration_countries,
    list_overseas_registration_relations,
    migrate_overseas_registration_history_schema,
    publish_overseas_registration_snapshot,
    register_controlled_overseas_tracking_document,
    stage_overseas_registration_snapshot,
)
from app.services import overseas_registration_comparison as comparison
from app.services.overseas_registration_preview import (
    MasterDataMatch,
    OverseasMasterDataMatchPreview,
    OverseasRegistrationPreview,
    OverseasRegistrationRelation,
    build_overseas_registration_preview,
)
from app.services.overseas_series_mappings import save_overseas_series_mapping


def _create_database(path: Path, controlled_file: Path) -> None:
    digest = hashlib.sha256(controlled_file.read_bytes()).hexdigest()
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        PRAGMA foreign_keys = ON;
        CREATE TABLE knowledge_documents (
            id INTEGER PRIMARY KEY,
            document_type TEXT NOT NULL DEFAULT 'registration_tracking',
            title TEXT NOT NULL DEFAULT '',
            file_path TEXT NOT NULL,
            file_name TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            version TEXT,
            market TEXT NOT NULL DEFAULT 'overseas',
            country TEXT,
            product_series TEXT,
            mime_type TEXT,
            source_status TEXT NOT NULL DEFAULT 'active'
        );
        CREATE TABLE product_series (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL
        );
        CREATE TABLE product_models (
            id INTEGER PRIMARY KEY,
            series_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            config_group TEXT
        );
        CREATE TABLE probe_models (
            id INTEGER PRIMARY KEY,
            model_number TEXT NOT NULL
        );
        INSERT INTO product_series VALUES (1, 'R&V10 series-Oversea');
        INSERT INTO product_models VALUES (10, 1, 'VINNO 10', 'V10');
        INSERT INTO probe_models VALUES (20, 'S2-9C');
        """
    )
    connection.execute(
        """
        INSERT INTO knowledge_documents (
            id, title, file_path, file_name, sha256
        ) VALUES (1, 'controlled', ?, ?, ?)
        """,
        (str(controlled_file), controlled_file.name, digest),
    )
    connection.commit()
    connection.close()


def _preview(controlled_file: Path, *, probe_model: str = "S2-9C"):
    digest = hashlib.sha256(controlled_file.read_bytes()).hexdigest()
    return OverseasRegistrationPreview(
        source_file=str(controlled_file),
        source_sha256=digest,
        snapshot_date="2026-08-19",
        records=(),
        relations=(
            OverseasRegistrationRelation(
                jurisdiction_code="TH",
                model_name="V10",
                probe_model=probe_model,
                registration_status="completed",
                address_version="unspecified",
                source_ref="已完成注册!A2:C2",
            ),
            OverseasRegistrationRelation(
                jurisdiction_code="BR",
                model_name="A3",
                probe_model="A2-5C",
                registration_status="completed",
                address_version="new",
                source_ref="新地址注册!A3:C3",
            ),
        ),
        summary={"normalized_relations": 2, "review_rows": 0},
    )


def _matches():
    return OverseasMasterDataMatchPreview(
        models=(
            MasterDataMatch("V10", "alias_candidate", ("VINNO 10",), (10,)),
            MasterDataMatch("A3", "registration_only_candidate"),
        ),
        probes=(
            MasterDataMatch("S2-9C", "direct", ("S2-9C",), (20,)),
            MasterDataMatch("A2-5C", "registration_only_candidate"),
        ),
        summary={},
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("new_address_sheet", ["新地址注册", "新地址注册-进行中"])
async def test_new_address_scope_is_queryable_alongside_and_separately_from_completed_history(
    tmp_path, new_address_sheet
):
    file = tmp_path / "overseas-fixture.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.title = "已完成注册"
    workbook.active.append(["国家", "机型", "探头"])
    workbook.active.append(["泰国", "VINNO 10", "S2-9C"])
    waiting = workbook.create_sheet("进行中-暂未收到销售反馈")
    waiting.append(["国家", "机型", "探头"])
    waiting.append(["泰国", "VINNO 10", "D3-6C"])
    new_address = workbook.create_sheet(new_address_sheet)
    for row in [
        ["国家", "机型", "探头"],
        ["泰国", "V10 series", "F2-5C"],
        ["泰国", "X99 Series", "G2-5C"],
        ["泰国", "P5", "/"],
        ["泰国", "A1", "不需要注册"],
        ["泰国", "X1", "G1-4P"],
    ]:
        new_address.append(row)
    workbook.save(file)
    database_path = tmp_path / "registrations.db"
    _create_database(database_path, file)
    save_overseas_series_mapping(database_path, source_name="V10 series", target_models=["VINNO 10"], confirmed_by="reviewer")
    staged = stage_overseas_registration_snapshot(
        database_path,
        preview=build_overseas_registration_preview(file, series_mappings={"v10series": ("VINNO 10",)}),
        matches=_matches(),
        source_document_id=1,
    )
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "UPDATE data_review_items SET review_status='excluded', updated_by='reviewer' WHERE source_ref=?",
            (f"{new_address_sheet}!A6:C6",),
        )
    assert staged["relation_count"] == 1

    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app = FastAPI()
    app.include_router(registration.router)

    async def database():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = database
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/overseas/countries")).json()["total"] == 0
            publish_overseas_registration_snapshot(database_path, snapshot_id=staged["snapshot_id"], confirmed_by="owner")
            countries = (await client.get("/overseas/countries")).json()["items"]
            assert {item["country_code"]: item["relation_count"] for item in countries} == {"TH": 1, "TH-NEW": 3}
            result = (await client.get("/overseas/relations", params={"country_code": "TH-NEW", "model_key": "vinno 10"})).json()
            assert result["total"] == 1
            item = result["items"][0]
            assert (item["registration_status"], item["probe_model"], item["data_scope"]) == (
                "in_progress", "F2-5C", "registration_tracking",
            )
            assert item["source_ref"] == f"{new_address_sheet}!A2:C2"
            assert not item["visible_in_current_config"]
            options = (await client.get("/overseas/models")).json()
            assert {option["model_name"] for option in options if option["country_code"] == "TH-NEW"} == {
                "VINNO 10", "X99 Series", "P5",
            }
            comparison_result = (await client.get("/overseas/comparison", params={"left": "TH", "right": "TH-NEW"})).json()
            rows = {row["probe_model"]: row for row in comparison_result["rows"]}
            assert rows["S2-9C"]["status"] == "left_only"
            assert rows["F2-5C"]["status"] == "right_only"
            assert rows["F2-5C"]["right"]["registration_status"] == "in_progress"
            assert rows["G2-5C"]["status"] == "scope_only"
            assert rows[""]["right"]["tracking_scope_status"] == "model_only"

        with sqlite3.connect(database_path) as connection:
            assert connection.execute("SELECT registration_status FROM overseas_registration_relations").fetchall() == [("completed",)]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_compare_snapshots_filters_both_versions_without_changing_active_view(tmp_path):
    def workbook(path, registered_probe, new_address_sheet):
        book = openpyxl.Workbook()
        book.active.title = "已完成注册"
        book.active.append(["国家", "机型", "探头"])
        book.active.append(["泰国", "V10", registered_probe])
        new_address = book.create_sheet(new_address_sheet)
        new_address.append(["国家", "机型", "探头"])
        new_address.append(["泰国", "V10", "X4-12L"])
        book.save(path)

    first, second = (tmp_path / "tracking-20260819.xlsx", tmp_path / "tracking-20261211.xlsx")
    workbook(first, "S2-9C", "新地址注册")
    workbook(second, "F2-5C", "新地址注册-进行中")
    database_path = tmp_path / "registrations.db"
    _create_database(database_path, first)
    target_document = register_controlled_overseas_tracking_document(
        database_path, second, controlled_root=tmp_path,
    )
    baseline = stage_overseas_registration_snapshot(
        database_path, preview=build_overseas_registration_preview(first),
        matches=_matches(), source_document_id=1,
    )["snapshot_id"]
    publish_overseas_registration_snapshot(database_path, snapshot_id=baseline, confirmed_by="owner")
    target = stage_overseas_registration_snapshot(
        database_path, preview=build_overseas_registration_preview(second),
        matches=_matches(), source_document_id=target_document["document_id"],
    )["snapshot_id"]
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app = FastAPI()
    app.include_router(registration.router)

    async def database():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = database
    url = "/overseas/snapshots/comparison"
    pair = {"baseline_id": baseline, "target_id": target}
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            options = (await client.get(url + "/models", params=pair)).json()
            assert {(item["country_code"], item["model_key"]) for item in options} == {("TH", "v10"), ("TH-NEW", "v10")}
            differences = (await client.get(url, params={**pair, "limit": 1})).json()
            assert differences["counts"] == {"added": 1, "removed": 1, "unchanged": 1}
            assert differences["total"] == 2
            assert [(row["probe_model"], row["change"]) for row in differences["rows"]] == [("F2-5C", "added")]
            second_page = (await client.get(url, params={**pair, "limit": 1, "skip": 1})).json()
            assert [(row["probe_model"], row["change"]) for row in second_page["rows"]] == [("S2-9C", "removed")]
            grouped = (await client.get(url, params={**pair, "grouped": True, "limit": 1})).json()
            assert grouped["counts"] == differences["counts"]
            assert grouped["total"] == 1
            assert grouped["rows"] == [{
                "country_code": "TH", "models": [{"key": "v10", "name": "V10"}],
                "probe_groups": [
                    {"change": "added", "tracking_scope_status": None, "probes": ["F2-5C"]},
                    {"change": "removed", "tracking_scope_status": None, "probes": ["S2-9C"]},
                ],
            }]
            tracking_query = {**pair, "country_code": "TH-NEW", "model_key": "v10", "change": "unchanged"}
            tracking = (await client.get(url, params=tracking_query)).json()["rows"][0]
            assert tracking["baseline_ref"] == "新地址注册!A2:C2"
            assert tracking["target_ref"] == "新地址注册-进行中!A2:C2"
            multi_market = (await client.get(url, params={
                **pair, "country_key": ["US", "TH-NEW"], "model_key": ["v10", "x1"],
                "grouped": True, "change": "unchanged",
            })).json()
            assert multi_market["total"] == 1
            assert multi_market["rows"][0]["country_code"] == "TH-NEW"
            assert multi_market["rows"][0]["models"] == [{"key": "v10", "name": "V10"}]
            disjoint = (await client.get(url, params={
                **pair, "country_code": "TH", "country_key": ["US", "TH-NEW"], "grouped": True,
            })).json()
            assert disjoint["total"] == 0
            missing_model = (await client.get(url, params={**tracking_query, "model_key": "x1"})).json()
            assert missing_model["total"] == 0
            active = (await client.get("/overseas/relations", params={"country_code": "TH"})).json()
            assert [item["probe_model"] for item in active["items"]] == ["S2-9C"]
            assert (await client.get(url, params={**pair, "target_id": baseline})).status_code == 422
            assert (await client.get(url, params={**pair, "target_id": 999})).status_code == 404
    finally:
        await engine.dispose()


def test_snapshot_grouping_merges_only_matching_market_and_probe_changes_before_pagination():
    from app.services.overseas_registration_comparison import group_snapshot_comparison

    def row(country, model, probe, change, scope=None):
        return dict(country_code=country, model_key=model.lower(), model_name=model,
                    probe_key=probe.lower(), probe_model=probe, change=change, tracking_scope_status=scope)

    rows = [
        row("TH", "A2", "P1", "added"), row("TH", "A2", "P2", "removed"),
        row("TH", "A3", "P2", "removed"), row("TH", "A3", "P1", "added"),
        row("TH", "A4", "P1", "removed"), row("TH", "A4", "P2", "added"),
        row("TH", "A5", "P1", "added", "needs_review"), row("TH", "A5", "P2", "removed"),
        row("US", "A2", "P1", "added"), row("US", "A2", "P2", "removed"),
        row("TH", "A2", "P3", "unchanged"),
    ]
    first = group_snapshot_comparison(rows, change=None, skip=0, limit=1)
    assert first.total == 4
    assert first.counts == {"added": 5, "removed": 5, "unchanged": 1}
    assert [(model.key, model.name) for model in first.rows[0].models] == [("a2", "A2"), ("a3", "A3")]
    assert [(group.change, group.probes) for group in first.rows[0].probe_groups] == [("added", ["P1"]), ("removed", ["P2"])]

    rest = group_snapshot_comparison(rows, change=None, skip=1, limit=3)
    assert [(group.country_code, [model.name for model in group.models]) for group in rest.rows] == [
        ("TH", ["A4"]), ("TH", ["A5"]), ("US", ["A2"]),
    ]
    unchanged = group_snapshot_comparison(rows, change="unchanged", skip=0, limit=1)
    assert unchanged.total == 1
    assert unchanged.rows[0].probe_groups[0].probes == ["P3"]


@pytest.mark.asyncio
async def test_compare_ce_with_a_country_and_filter_by_registered_model(tmp_path, monkeypatch):
    controlled_file = tmp_path / "controlled.xls"
    controlled_file.write_bytes(b"country tracking fixture")
    database_path = tmp_path / "registrations.db"
    _create_database(database_path, controlled_file)
    migrate_overseas_registration_history_schema(database_path)
    preview = _preview(controlled_file)
    relevant, unrelated = preview.relations
    staged = stage_overseas_registration_snapshot(
        database_path,
        preview=replace(preview, relations=(
            relevant, replace(relevant, probe_model="LOCAL", source_ref="Country!D4"),
            replace(relevant, address_version="new", source_ref="Country!D8"),
            replace(unrelated, jurisdiction_code="TH"),
        )),
        matches=_matches(),
        source_document_id=1,
    )
    publish_overseas_registration_snapshot(database_path, snapshot_id=staged["snapshot_id"], confirmed_by="owner")

    ce_pdf = tmp_path / "reference.pdf"
    ce_pdf.write_bytes(b"%PDF-1.4 test source")
    (tmp_path / comparison.CE_INDEX_NAME).write_text(json.dumps({
        "source_file": ce_pdf.name, "source_sha256": hashlib.sha256(ce_pdf.read_bytes()).hexdigest(),
        "title": "MDR test", "date": "2026-04-29",
        "groups": [{"model_pages": {"VINNO V10": 3}, "probe_pages": [2, 3], "probes": ["S2-9C", "CE-ONLY"]}],
    }), encoding="utf-8")
    monkeypatch.setattr(comparison, "CE_REFERENCE_DIR", tmp_path)

    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app = FastAPI()
    app.include_router(registration.router)

    async def database():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = database
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            options = (await client.get("/overseas/models", params={"include_ce": True})).json()
            assert {(item["country_code"], item["comparison_key"]) for item in options} == {
                ("TH", "v10"), ("TH", "a3"), ("CE", "v10"),
            }
            ce = (await client.get("/overseas/relations", params={
                "country_code": "CE", "model_key": "vinno v10", "skip": 1, "limit": 1,
            })).json()
            assert ce["total"] == 2
            assert ce["items"] == [{
                "id": "ce:vinno v10:ce-only", "country_code": "CE",
                "model_name": "VINNO V10", "probe_model": "CE-ONLY",
                "registration_status": "reference_listed", "snapshot_date": "2026-04-29",
                "data_scope": "ce_reference", "source_ref": "机型第 3 页 · 探头第 2、3 页", "ce_page": 2,
            }]
            ce_filtered = (await client.get("/overseas/relations", params={
                "country_code": "CE", "q": "ｓ２-９ｃ",
            })).json()
            assert ce_filtered["total"] == 1
            assert ce_filtered["items"][0]["probe_model"] == "S2-9C"
            ce_unmatched = (await client.get("/overseas/relations", params={
                "country_code": "CE", "model_key": "unknown",
            })).json()
            assert ce_unmatched["total"] == 0
            filtered = (await client.get("/overseas/relations", params={
                "country_code": "TH", "model_key": "v10", "limit": 1, "skip": 1,
            })).json()
            assert filtered["total"] == 3
            assert len(filtered["items"]) == 1 and filtered["items"][0]["model_name"] == "V10"
            response = await client.get("/overseas/comparison", params={"left": "CE", "right": "TH"})
            assert response.status_code == 200
            result = response.json()
            assert result["left_available"] and result["right_available"]
            rows = {row["probe_model"]: row for row in result["rows"]}
            assert {probe: row["status"] for probe, row in rows.items()} == {
                "A2-5C": "unpaired", "CE-ONLY": "left_only", "LOCAL": "right_only", "S2-9C": "both",
            }
            assert rows["S2-9C"]["left"]["ce_page"] == 2
            assert rows["S2-9C"]["right"]["snapshot_id"] == staged["snapshot_id"]
            assert rows["S2-9C"]["left"]["source_refs"] == ["机型第 3 页", "探头第 2、3 页"]
            assert len(rows["S2-9C"]["right"]["source_refs"]) == 2
            scoped = (await client.get("/overseas/comparison", params={
                "left": "CE", "right": "TH", "model_key": "v10", "q": "LOCAL",
            })).json()
            assert [row["status"] for row in scoped["rows"]] == ["right_only"]
            assert (await client.get("/overseas/comparison", params={"left": "TH", "right": "TH"})).status_code == 422
            assert (await client.get("/overseas/ce-reference")).content == ce_pdf.read_bytes()
            ce_pdf.write_bytes(b"changed version")
            assert (await client.get("/overseas/ce-reference")).status_code == 409
            assert (await client.get("/overseas/relations", params={"country_code": "CE"})).status_code == 409
            ce_pdf.unlink()
            (tmp_path / comparison.CE_INDEX_NAME).unlink()
            assert (await client.get("/overseas/relations", params={"country_code": "CE"})).status_code == 404
            missing = (await client.get("/overseas/comparison", params={"left": "CE", "right": "TH"})).json()
            assert not missing["left_available"]
            assert {row["status"] for row in missing["rows"]} == {"unpaired"}
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_workbook_preview_opens_the_snapshot_version_at_the_cited_row(tmp_path):
    source = tmp_path / "overseas-test.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.title = "原表"
    workbook.active.append(["国家", "型号", "探头"])
    workbook.active.cell(row=589, column=2, value="Series test")
    workbook.active.cell(row=589, column=3, value="P-10")
    workbook.create_sheet("其他资料").append(["说明"])
    workbook.save(source)

    database_path = tmp_path / "registrations.db"
    _create_database(database_path, source)
    migrate_overseas_registration_history_schema(database_path)
    staged = stage_overseas_registration_snapshot(
        database_path, preview=_preview(source), matches=_matches(), source_document_id=1,
    )
    endpoint = f"/overseas/snapshots/{staged['snapshot_id']}/workbook"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app = FastAPI()
    app.include_router(registration.router)

    async def database():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = database
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get(endpoint)).status_code == 404
            publish_overseas_registration_snapshot(database_path, snapshot_id=staged["snapshot_id"], confirmed_by="owner")
            response = await client.get(endpoint, params={"sheet": "原表", "row": 589})
            assert response.status_code == 200, response.text
            payload = response.json()
            assert payload["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
            first, second = payload["sheets"]
            assert first["row_start"] > 1 and first["truncated"]
            assert first["rows"][589 - first["row_start"]] == ["", "Series test", "P-10"]
            assert second["row_start"] == 1 and second["rows"] == [["说明"]]
            source.write_bytes(b"wrong version")
            assert (await client.get(endpoint)).status_code == 409
    finally:
        await engine.dispose()


def test_history_orm_does_not_take_columns_from_product_registration_links():
    product_link_columns = set(ProductRegistrationModelLink.__table__.columns.keys())
    history_columns = set(OverseasRegistrationRelationModel.__table__.columns.keys())

    assert {
        "product_model_id",
        "registration_model_id",
        "registration_package_id",
        "mapping_type",
        "source",
        "review_status",
    } <= product_link_columns
    assert "registration_model_id" not in history_columns
    assert "registration_package_id" not in history_columns
    assert OverseasRegistrationSnapshot.__table__.c.status.server_default is not None


def test_registers_controlled_tracking_document_idempotently(tmp_path):
    controlled_root = tmp_path / "Obsidian" / "受控材料"
    controlled_file = controlled_root / "注册跟踪表" / "海外注册跟踪表-20260819.xls"
    controlled_file.parent.mkdir(parents=True)
    controlled_file.write_bytes(b"controlled overseas registration")
    database_path = tmp_path / "product_config.db"
    _create_database(database_path, controlled_file)
    connection = sqlite3.connect(database_path)
    connection.execute("DELETE FROM knowledge_documents")
    connection.commit()
    connection.close()

    first = register_controlled_overseas_tracking_document(
        database_path,
        controlled_file,
        controlled_root=controlled_root,
    )
    repeated = register_controlled_overseas_tracking_document(
        database_path,
        controlled_file,
        controlled_root=controlled_root,
    )

    assert first["document_id"] == repeated["document_id"]
    assert first["status"] == "inserted"
    assert repeated["status"] == "unchanged"
    connection = sqlite3.connect(database_path)
    row = connection.execute(
        """
        SELECT document_type, title, file_path, version, market, country,
               product_series, mime_type, source_status
        FROM knowledge_documents WHERE id = ?
        """,
        (first["document_id"],),
    ).fetchone()
    connection.close()
    assert row == (
        "registration_tracking",
        "海外注册跟踪表-20260819",
        str(controlled_file.resolve()),
        "2026-08-19",
        "overseas",
        None,
        None,
        "application/vnd.ms-excel",
        "active",
    )

    outside = tmp_path / "outside.xls"
    outside.write_bytes(b"outside")
    with pytest.raises(ValueError, match="受控材料目录"):
        register_controlled_overseas_tracking_document(
            database_path,
            outside,
            controlled_root=controlled_root,
        )


def test_stage_deduplicates_same_business_relation_from_multiple_source_rows(tmp_path):
    controlled_file = tmp_path / "controlled.xls"
    controlled_file.write_bytes(b"controlled overseas registration")
    database_path = tmp_path / "product_config.db"
    _create_database(database_path, controlled_file)
    migrate_overseas_registration_history_schema(database_path)
    original = _preview(controlled_file).relations[0]
    preview = replace(
        _preview(controlled_file),
        relations=(original, replace(original, source_ref="已完成注册!A9:C9")),
    )

    staged = stage_overseas_registration_snapshot(
        database_path,
        preview=preview,
        matches=_matches(),
        source_document_id=1,
    )

    assert staged["relation_count"] == 1
    connection = sqlite3.connect(database_path)
    assert connection.execute(
        "SELECT source_ref FROM overseas_registration_relations"
    ).fetchall() == [("已完成注册!A2:C2",)]
    connection.close()


async def _client_for(database_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app = FastAPI()
    app.include_router(registration.router, prefix="/api/registrations")

    async def override_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    return (
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ),
        engine,
    )


@pytest.mark.asyncio
async def test_history_layer_keeps_drafts_out_of_queries_and_master_data_unchanged(
    tmp_path,
):
    controlled_file = tmp_path / "controlled.xls"
    controlled_file.write_bytes(b"controlled overseas registration")
    database_path = tmp_path / "product_config.db"
    _create_database(database_path, controlled_file)

    migrate_overseas_registration_history_schema(database_path)
    migrate_overseas_registration_history_schema(database_path)
    staged = stage_overseas_registration_snapshot(
        database_path,
        preview=_preview(controlled_file),
        matches=_matches(),
        source_document_id=1,
    )

    assert staged == {
        "snapshot_id": 1,
        "status": "draft",
        "revision": 0,
        "reused": False,
        "relation_count": 2,
        "country_count": 2,
        "model_count": 2,
        "probe_count": 2,
    }
    connection = sqlite3.connect(database_path)
    assert connection.execute("SELECT COUNT(*) FROM product_models").fetchone()[0] == 1
    assert connection.execute("SELECT COUNT(*) FROM probe_models").fetchone()[0] == 1
    v10 = connection.execute(
        """
        SELECT model_name, model_match_status, product_model_id,
               probe_match_status, probe_model_id
        FROM overseas_registration_relations WHERE model_name = 'V10'
        """
    ).fetchone()
    assert v10 == ("V10", "alias_candidate", 10, "direct", 20)
    connection.close()

    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        items, total = await list_overseas_registration_relations(
            session, country_code="TH", query=None, skip=0, limit=100
        )
    await engine.dispose()
    assert items == []
    assert total == 0


@pytest.mark.asyncio
async def test_publish_exposes_history_and_supersedes_previous_snapshot(tmp_path):
    controlled_file = tmp_path / "controlled.xls"
    controlled_file.write_bytes(b"first overseas registration")
    database_path = tmp_path / "product_config.db"
    _create_database(database_path, controlled_file)
    migrate_overseas_registration_history_schema(database_path)

    first = stage_overseas_registration_snapshot(
        database_path,
        preview=_preview(controlled_file),
        matches=_matches(),
        source_document_id=1,
    )
    publish_overseas_registration_snapshot(
        database_path, snapshot_id=first["snapshot_id"], confirmed_by="owner"
    )

    controlled_file.write_bytes(b"second overseas registration")
    digest = hashlib.sha256(controlled_file.read_bytes()).hexdigest()
    connection = sqlite3.connect(database_path)
    connection.execute(
        "UPDATE knowledge_documents SET sha256 = ? WHERE id = 1", (digest,)
    )
    connection.commit()
    connection.close()
    second = stage_overseas_registration_snapshot(
        database_path,
        preview=_preview(controlled_file, probe_model="S2-9CB"),
        matches=_matches(),
        source_document_id=1,
    )
    publish_overseas_registration_snapshot(
        database_path, snapshot_id=second["snapshot_id"], confirmed_by="owner"
    )

    connection = sqlite3.connect(database_path)
    assert connection.execute(
        "SELECT id, status FROM overseas_registration_snapshots ORDER BY id"
    ).fetchall() == [(1, "superseded"), (2, "active")]
    connection.close()

    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        countries = await list_overseas_registration_countries(session)
        items, total = await list_overseas_registration_relations(
            session, country_code="TH", query="S2-9CB", skip=0, limit=100
        )
    await engine.dispose()

    assert countries == [
        {"country_code": "BR", "relation_count": 1},
        {"country_code": "TH", "relation_count": 1},
    ]
    assert total == 1
    assert items[0]["model_name"] == "V10"
    assert items[0]["probe_model"] == "S2-9CB"
    assert items[0]["data_scope"] == "registration_history"
    assert items[0]["visible_in_current_config"] is False
    assert items[0]["snapshot_date"] == "2026-08-19"


def test_stage_rejects_uncontrolled_or_changed_source(tmp_path):
    controlled_file = tmp_path / "controlled.xls"
    controlled_file.write_bytes(b"controlled overseas registration")
    database_path = tmp_path / "product_config.db"
    _create_database(database_path, controlled_file)
    migrate_overseas_registration_history_schema(database_path)

    controlled_file.write_bytes(b"changed after registration")
    with pytest.raises(ValueError, match="哈希"):
        stage_overseas_registration_snapshot(
            database_path,
            preview=_preview(controlled_file),
            matches=_matches(),
            source_document_id=1,
        )


@pytest.mark.asyncio
async def test_overseas_snapshot_api_stages_then_explicitly_publishes(
    tmp_path,
    monkeypatch,
):
    controlled_file = tmp_path / "controlled.xls"
    controlled_file.write_bytes(b"controlled overseas registration")
    database_path = tmp_path / "product_config.db"
    _create_database(database_path, controlled_file)
    migrate_overseas_registration_history_schema(database_path)
    monkeypatch.setattr(
        registration,
        "build_overseas_registration_preview",
        lambda _, **_kwargs: _preview(controlled_file),
    )
    monkeypatch.setattr(
        registration,
        "match_overseas_registration_master_data",
        lambda *_: _matches(),
    )
    client, engine = await _client_for(database_path)

    async with client:
        staged = await client.post(
            "/api/registrations/overseas/snapshots/drafts",
            json={"source_document_id": 1},
        )
        hidden = await client.get("/api/registrations/overseas/relations")
        snapshots_draft = await client.get("/api/registrations/overseas/snapshots")
        published = await client.post(
            "/api/registrations/overseas/snapshots/1/publish",
            json={"confirmed_by": "owner"},
        )
        snapshots_active = await client.get("/api/registrations/overseas/snapshots")
        visible = await client.get(
            "/api/registrations/overseas/relations",
            params={"country_code": "TH", "q": "V10"},
        )
    await engine.dispose()

    assert staged.status_code == 200, staged.text
    assert staged.json()["status"] == "draft"
    assert hidden.json()["total"] == 0
    # 草稿快照必须出现在快照列表里，否则界面无从发现「有待发布的草稿」
    assert snapshots_draft.status_code == 200
    assert snapshots_draft.json()["items"][0]["status"] == "draft"
    assert snapshots_draft.json()["items"][0]["relation_count"] > 0
    assert published.status_code == 200
    assert published.json() == {"snapshot_id": 1, "status": "active"}
    assert snapshots_active.json()["items"][0]["status"] == "active"
    assert visible.status_code == 200
    assert visible.json()["total"] == 1
    assert visible.json()["items"][0]["visible_in_current_config"] is False


@pytest.mark.asyncio
async def test_overseas_name_mapping_api_round_trip(tmp_path):
    """确认映射可增、可查、可删：登记一次以后导入自动沿用。"""

    controlled_file = tmp_path / "controlled.xls"
    controlled_file.write_bytes(b"controlled overseas registration")
    database_path = tmp_path / "product_config.db"
    _create_database(database_path, controlled_file)
    migrate_overseas_registration_history_schema(database_path)
    client, engine = await _client_for(database_path)

    async with client:
        created = await client.post(
            "/api/registrations/overseas/name-mappings",
            json={
                "entity_type": "probe",
                "source_name": "X4-12",
                "target_name": "X4-12L",
                "confirmed_by": "product_owner",
                "change_note": "与研发确认是同一把",
            },
        )
        listed = await client.get("/api/registrations/overseas/name-mappings")
        invalid = await client.post(
            "/api/registrations/overseas/name-mappings",
            json={
                "entity_type": "unknown",
                "source_name": "X",
                "target_name": "Y",
                "confirmed_by": "owner",
            },
        )
        deleted = await client.delete(
            "/api/registrations/overseas/name-mappings",
            params={"entity_type": "probe", "source_name": "X4-12"},
        )
        after = await client.get("/api/registrations/overseas/name-mappings")
    await engine.dispose()

    assert created.status_code == 200, created.text
    assert created.json()["target_name"] == "X4-12L"
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["change_note"] == "与研发确认是同一把"
    assert invalid.status_code == 422
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True}
    assert after.json()["total"] == 0
