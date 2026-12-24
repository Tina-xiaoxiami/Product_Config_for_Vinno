"""Regression contracts for configuration workbook import/export safety."""

import io
import json
import re
from zipfile import ZipFile

import openpyxl
import pytest
import pytest_asyncio
from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api import import_export
from app.api.import_export import (
    ExportRequest,
    OriginalExportRequest,
    cleanup_duplicate_models,
    export_excel,
    import_excel,
    preview_import,
)
from app.database import Base
from app.models import (
    ConfigDraft,
    ConfigItem,
    ConfigValue,
    ConfigVersion,
    DraftBatch,
    ImportHistory,
    ProductModel,
    ProductSeries,
)
from app.models.product_model import ProductModelIdentity
from app.services.original_config_workbook import export_original_workbook


SOURCE_UUID = "c5ec14b2-5715-40e8-ac91-31e8507abf26"
OTHER_UUID = "11382324-b343-4924-8dc2-a2d132c694a3"
CONFIG_FIELDS = ("final_config", "current_config", "selection_config", "rd_status")


@pytest_asyncio.fixture
async def db(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'contracts.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        yield session
    await engine.dispose()


def _upload(workbook: openpyxl.Workbook, filename: str = "config.xlsx") -> UploadFile:
    stream = io.BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return UploadFile(filename=filename, file=stream)


def _workbook(series_models: list[tuple[str, str]], *, labels=None, values=None):
    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    column = 6
    width = len(labels) if labels else 4
    for series_name, model_header in series_models:
        worksheet.merge_cells(
            start_row=1,
            start_column=column,
            end_row=1,
            end_column=column + width - 1,
        )
        worksheet.cell(1, column, series_name)
        worksheet.merge_cells(
            start_row=2,
            start_column=column,
            end_row=2,
            end_column=column + width - 1,
        )
        worksheet.cell(2, column, model_header)
        if labels:
            for offset, label in enumerate(labels):
                worksheet.cell(3, column + offset, label)
        column += width
    worksheet["A4"] = "Optional Features"
    for index, value in enumerate(["Feature", "V1", "100", "功能", "Feature"], 1):
        worksheet.cell(5, index, value)
    for index, value in enumerate(values or ["FINAL", "CURRENT", "SELECT", "DONE"], 6):
        worksheet.cell(5, index, value)
    return workbook


async def _seed_config(db, *, with_snapshot: bool = False):
    series = ProductSeries(id=1, name="China")
    model = ProductModel(id=1, series_id=1, name="M", sort_order=0)
    item = ConfigItem(
        id=1,
        category="Optional Features",
        row_index=5,
        rd_name="Feature",
        v_code="V1",
        ipn="100",
        zh_desc="功能",
        en_desc="Feature",
    )
    db.add_all([series, model, item])
    await db.flush()
    db.add_all(
        [
            ProductModelIdentity(
                series_id=1,
                model_id=1,
                source_uuid=SOURCE_UUID,
                aliases_json='["M"]',
                historical_ids_json="[]",
            ),
            ConfigValue(
                item_id=1,
                model_id=1,
                final_config="FINAL",
                current_config="CURRENT",
                selection_config="SELECT",
                rd_status="DONE",
            ),
        ]
    )
    if with_snapshot:
        snapshot = {
            "models": [{"id": 1, "name": "M", "source_uuid": SOURCE_UUID}],
            "items": [
                {
                    "id": 1,
                    "ipn": "100",
                    "category": "Optional Features",
                    "values": {
                        "1": {
                            "final_config": "FINAL",
                            "current_config": "CURRENT",
                            "selection_config": "SELECT",
                            "rd_status": "DONE",
                        }
                    },
                }
            ],
        }
        db.add(
            ConfigVersion(
                series_id=1,
                version_number="1.0.0",
                snapshot_data=json.dumps(snapshot),
            )
        )
    await db.commit()
    return model, item


async def _seed_structural_draft(db, change_type: str, *, with_snapshot: bool):
    await _seed_config(db, with_snapshot=with_snapshot)
    batch = DraftBatch(id="structural-reimport", series_id=1, status="draft")
    db.add(batch)
    db.add(
        ConfigDraft(
            series_id=1,
            batch_id=batch.id,
            change_type=change_type,
            item_id=1,
            model_id=1,
            field_name=None,
        )
    )
    await db.commit()


async def _field_draft_patch(db, change_type: str):
    await _seed_config(db, with_snapshot=True)
    value = await db.scalar(
        select(ConfigValue).where(
            ConfigValue.item_id == 1,
            ConfigValue.model_id == 1,
        )
    )
    value.current_config = "X"
    batch = DraftBatch(
        id="field-reimport",
        series_id=1,
        status="draft",
        total_count=1,
        create_count=1 if change_type == "create" else 0,
        delete_count=1 if change_type == "delete" else 0,
    )
    db.add(batch)
    db.add(
        ConfigDraft(
            series_id=1,
            batch_id=batch.id,
            change_type=change_type,
            item_id=1,
            model_id=1,
            field_name="current_config",
            old_value="CURRENT",
            new_value="X",
        )
    )
    await db.commit()
    exported = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="1",
            model_ids="1",
            visible_fields="current_config",
        ),
        db,
    )
    return openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))


async def _seed_matrix(db):
    series = ProductSeries(id=1, name="China")
    models = [
        ProductModel(id=1, series_id=1, name="M1", sort_order=0),
        ProductModel(id=2, series_id=1, name="M2", sort_order=1),
    ]
    items = [
        ConfigItem(id=1, category="Optional Features", row_index=5, rd_name="F1", ipn="100"),
        ConfigItem(id=2, category="Optional Features", row_index=6, rd_name="F2", ipn="200"),
    ]
    db.add_all([series, *models, *items])
    await db.flush()
    values = []
    snapshot_items = []
    for item in items:
        item_values = {}
        for model in models:
            text = f"{item.ipn}-{model.name}"
            fields = {
                "final_config": f"FINAL-{text}",
                "current_config": text,
                "selection_config": f"SELECT-{text}",
                "rd_status": f"STATUS-{text}",
            }
            values.append(ConfigValue(item_id=item.id, model_id=model.id, **fields))
            item_values[str(model.id)] = fields
        snapshot_items.append(
            {
                "id": item.id,
                "ipn": item.ipn,
                "category": item.category,
                "values": item_values,
            }
        )
    db.add_all(values)
    db.add(
        ConfigVersion(
            series_id=1,
            version_number="1.0.0",
            snapshot_data=json.dumps(
                {
                    "models": [{"id": model.id, "name": model.name} for model in models],
                    "items": snapshot_items,
                }
            ),
        )
    )
    await db.commit()


async def _response_bytes(response) -> bytes:
    chunks = []
    async for chunk in response.body_iterator:
        chunks.append(chunk)
    return b"".join(chunks)


@pytest.mark.asyncio
async def test_preview_keeps_noncontiguous_series_ranges_separate(db):
    workbook = _workbook(
        [
            ("A", f"A1//{SOURCE_UUID}"),
            ("B", f"B1//{SOURCE_UUID}"),
            ("A", f"A2//{OTHER_UUID}"),
        ]
    )

    result = await preview_import(_upload(workbook), db)

    by_series = {entry["name"]: entry["models"] for entry in result["series"]}
    assert by_series == {"A": ["A1", "A2"], "B": ["B1"]}
    assert result["summary"]["total_models"] == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("headers,message", [
    ((f"M//{SOURCE_UUID}", f"N//{SOURCE_UUID.upper()}"), "F2、J2.*源编号重复"),
    ((f"M//{SOURCE_UUID}", "M"), "必须分别提供源编号"),
    (("M", f"M//{SOURCE_UUID}"), "必须分别提供源编号"),
])
async def test_reject_ambiguous_headers_before_writes(db, headers, message):
    workbook = _workbook([("China", header) for header in headers])
    for operation in (preview_import, import_excel):
        with pytest.raises(HTTPException, match=message):
            await operation(_upload(workbook), db=db)
    assert await db.scalar(select(func.count()).select_from(ProductSeries)) == 0


@pytest.mark.asyncio
async def test_same_name_sources_keep_values_drafts_and_export_after_reordering(db):
    await _seed_config(db, with_snapshot=True)
    existing = f"M//{SOURCE_UUID}"
    other = f"M//{OTHER_UUID}"
    baseline = ["FINAL", "CURRENT", "SELECT", "DONE"]
    new = ["X", "O", "X", "DONE"]
    workbook = _workbook([("China", other), ("China", existing)], values=new + baseline)
    result = await preview_import(_upload(workbook), db)
    assert result["summary"]["total_models"] == 2
    assert await db.scalar(select(func.count()).select_from(ProductModel)) == 1
    await import_excel(_upload(workbook), db=db)
    second = await db.scalar(select(ProductModelIdentity.model_id).where(
        ProductModelIdentity.source_uuid == OTHER_UUID
    ))
    assert second and second != 1
    assert (await db.execute(select(ConfigDraft.model_id, ConfigDraft.change_type))).all() == [(second, "create")]
    reordered = _workbook([("China", existing), ("China", other)], values=baseline + new)
    again = await preview_import(_upload(reordered), db)
    assert again["impact"]["changed_cells"] == 0
    await import_excel(_upload(reordered), db=db)
    values = await db.execute(select(ConfigValue.model_id, ConfigValue.current_config))
    assert dict(values.all()) == {1: "CURRENT", second: "O"}

    response = await export_excel(ExportRequest(
        series_id=1, model_ids=f"1,{second}", visible_fields="current_config",
    ), db)
    exported = openpyxl.load_workbook(io.BytesIO(await _response_bytes(response)))
    assert [exported.active[cell].value for cell in ("F2", "G2")] == [existing, other]
    assert (await preview_import(_upload(exported), db))["impact"]["changed_cells"] == 0

    with pytest.raises(HTTPException, match="请在表头提供源编号"):
        await preview_import(_upload(_workbook([("China", "M")])), db)
    only_other = _workbook([("China", other)], values=new)
    await import_excel(_upload(only_other), db=db)
    assert await db.scalar(select(ConfigDraft.id).where(ConfigDraft.model_id == 1)) is None


@pytest.mark.asyncio
async def test_namesakes_leave_unbound_legacy_model_untouched(db):
    legacy = ProductModel(id=1, series_id=1, name="M", is_enabled=False)
    db.add_all([ProductSeries(id=1, name="China"), legacy])
    await db.commit()
    workbook = _workbook([("China", f"M//{s}") for s in (SOURCE_UUID, OTHER_UUID)],
                         values=["X"] * 4 + ["O"] * 4)
    result = await preview_import(_upload(workbook), db)
    assert len({m["model_name"] for m in result["impact"]["models"]}) == 2
    await import_excel(_upload(workbook), db=db)
    assert await db.scalar(select(func.count()).select_from(ProductModel)) == 3
    assert await db.scalar(select(ConfigValue.id).where(ConfigValue.model_id == 1)) is None
    assert await db.scalar(select(ProductModelIdentity.id).where(ProductModelIdentity.model_id == 1)) is None
    assert not (await db.get(ProductModel, 1)).is_enabled


@pytest.mark.asyncio
async def test_preview_of_new_valid_identity_has_no_database_side_effects(db):
    db.add(ProductSeries(id=1, name="China"))
    await db.commit()

    result = await preview_import(
        _upload(_workbook([("China", f"New model//{SOURCE_UUID}")])),
        db,
    )

    assert result["series"][0]["models"] == ["New model"]
    assert await db.scalar(select(func.count()).select_from(ProductModel)) == 0
    assert await db.scalar(select(func.count()).select_from(ProductModelIdentity)) == 0


@pytest.mark.asyncio
async def test_preview_and_import_reject_duplicate_normalized_ipn_rows_before_writes(db):
    workbook = _workbook([("China", "M")])
    worksheet = workbook.active
    duplicate = ["Second", "V2", " 100 ", "第二", "Second", "F2", "C2", "S2", "R2"]
    for column, value in enumerate(duplicate, 1):
        worksheet.cell(6, column, value)

    for operation in (
        lambda: preview_import(_upload(workbook), db),
        lambda: import_excel(_upload(workbook), series_name=None, db=db),
    ):
        with pytest.raises(HTTPException, match=r"IPN 100.*第 5、6 行") as error:
            await operation()
        assert error.value.status_code == 400

    assert await db.scalar(select(func.count()).select_from(ProductSeries)) == 0
    assert await db.scalar(select(func.count()).select_from(ProductModel)) == 0
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 0
    assert await db.scalar(select(func.count()).select_from(ConfigValue)) == 0


@pytest.mark.asyncio
async def test_preview_and_import_reject_series_without_model_columns_before_writes(db):
    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    worksheet["A4"] = "Optional Features"
    for column, value in enumerate(["Orphan", "V1", "100", "孤儿", "Orphan"], 1):
        worksheet.cell(5, column, value)

    for operation in (
        lambda: preview_import(_upload(workbook, "NoModel.xlsx"), db),
        lambda: import_excel(
            _upload(workbook, "NoModel.xlsx"),
            series_name=None,
            db=db,
        ),
    ):
        with pytest.raises(HTTPException, match="NoModel.*至少.*一个型号") as error:
            await operation()
        assert error.value.status_code == 400

    assert await db.scalar(select(func.count()).select_from(ProductSeries)) == 0
    assert await db.scalar(select(func.count()).select_from(ProductModel)) == 0
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 0


@pytest.mark.asyncio
async def test_multi_series_import_reuses_new_ipn_and_preserves_each_model_value(db):
    workbook = _workbook(
        [("Oversea", "M"), ("China", "M")],
        values=["X", "X", "X", "DONE", "O", "O", "O", "DONE"],
    )
    await preview_import(_upload(workbook), db)
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 0

    await import_excel(_upload(workbook), series_name=None, db=db)
    item = (await db.scalars(select(ConfigItem).where(ConfigItem.ipn == "100"))).one()
    await preview_import(_upload(workbook), db)
    await import_excel(_upload(workbook), series_name=None, db=db)

    values = await db.execute(
        select(ProductSeries.name, ConfigValue.item_id, ConfigValue.current_config)
        .select_from(ConfigValue)
        .join(ProductModel, ConfigValue.model_id == ProductModel.id)
        .join(ProductSeries, ProductModel.series_id == ProductSeries.id)
    )
    assert sorted(values.all()) == [("China", item.id, "O"), ("Oversea", item.id, "X")]
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 1


@pytest.mark.asyncio
async def test_full_import_never_guesses_omitted_duplicate_ipn_for_delete_draft(db):
    await _seed_config(db, with_snapshot=True)
    db.add(ConfigItem(id=2, category="Optional Features", row_index=6, ipn=" 100 "))
    await db.commit()
    workbook = _workbook([("China", "M")])
    workbook.active["C5"] = "200"
    for operation in (preview_import, import_excel):
        with pytest.raises(HTTPException, match="IPN 100.*删除草稿"):
            await operation(_upload(workbook), db=db)
    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 2


@pytest.mark.asyncio
async def test_legacy_split_ipn_targets_only_the_matching_series(db):
    await _seed_config(db)
    db.add_all([
        ProductSeries(id=2, name="Oversea"),
        ProductModel(id=2, series_id=2, name="M", sort_order=0),
        ConfigItem(id=2, category="Optional Features", row_index=5, rd_name="Feature",
                   v_code="V1", ipn="100", zh_desc="功能", en_desc="Feature"),
        ConfigValue(item_id=2, model_id=2, current_config="OLD"),
    ])
    await db.commit()

    async def check_rejected(workbook):
        for operation in (preview_import, import_excel):
            with pytest.raises(HTTPException, match="IPN 100.*无法安全导入"):
                await operation(_upload(workbook), db=db)

    await check_rejected(_workbook([("New", "M")]))
    different = _workbook([("China", "M")])
    different.active["B5"] = "V2"
    await check_rejected(different)

    workbook = _workbook(
        [("Oversea", "M"), ("China", "M")],
        values=["X", "X", "X", "DONE", "O", "O", "O", "DONE"],
    )
    await preview_import(_upload(workbook), db)
    assert (await db.scalar(select(ConfigValue).where(ConfigValue.item_id == 2))).current_config == "OLD"
    await import_excel(_upload(workbook), series_name=None, db=db)
    values = await db.execute(select(ConfigValue.item_id, ConfigValue.model_id, ConfigValue.current_config))
    assert sorted(values.all()) == [(1, 1, "O"), (2, 2, "X")]

    db.add(ConfigValue(item_id=2, model_id=1, current_config="X"))
    await db.commit()
    await check_rejected(workbook)


@pytest.mark.asyncio
async def test_preview_and_import_reject_ambiguous_database_ipn_before_writes(db):
    db.add_all(
        [
            ConfigItem(
                id=1,
                category="Optional Features",
                row_index=5,
                rd_name="First",
                ipn=" 100 ",
            ),
            ConfigItem(
                id=2,
                category="Optional Features",
                row_index=6,
                rd_name="Second",
                ipn="100",
            ),
        ]
    )
    await db.commit()
    workbook = _workbook([("China", "M")])

    for operation in (
        lambda: preview_import(_upload(workbook), db),
        lambda: import_excel(_upload(workbook), series_name=None, db=db),
    ):
        with pytest.raises(HTTPException, match=r"IPN 100.*数据库中对应 2 条") as error:
            await operation()
        assert error.value.status_code == 400

    assert await db.scalar(select(func.count()).select_from(ProductSeries)) == 0
    assert await db.scalar(select(func.count()).select_from(ProductModel)) == 0
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 2


@pytest.mark.asyncio
async def test_partial_one_column_export_roundtrip_preserves_hidden_fields(db):
    await _seed_config(db, with_snapshot=True)
    exported = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="1",
            model_ids="1",
            visible_fields="current_config",
        ),
        db,
    )
    payload = await _response_bytes(exported)
    worksheet = openpyxl.load_workbook(io.BytesIO(payload)).active
    assert worksheet["F3"].value == "当前配置"
    assert worksheet["F6"].value == "CURRENT"

    await import_excel(
        UploadFile(filename="roundtrip.xlsx", file=io.BytesIO(payload)),
        series_name=None,
        db=db,
    )

    value = await db.scalar(select(ConfigValue).where(ConfigValue.item_id == 1))
    assert {field: getattr(value, field) for field in CONFIG_FIELDS} == {
        "final_config": "FINAL",
        "current_config": "CURRENT",
        "selection_config": "SELECT",
        "rd_status": "DONE",
    }
    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0


@pytest.mark.asyncio
async def test_patch_roundtrip_does_not_turn_empty_placeholder_into_a_change(db):
    await _seed_config(db, with_snapshot=True)
    value = await db.scalar(select(ConfigValue).where(ConfigValue.item_id == 1))
    value.current_config = None
    version = await db.scalar(select(ConfigVersion))
    snapshot = json.loads(version.snapshot_data)
    snapshot["items"][0]["values"]["1"]["current_config"] = None
    version.snapshot_data = json.dumps(snapshot)
    await db.commit()

    exported = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="1",
            model_ids="1",
            visible_fields="current_config",
        ),
        db,
    )
    payload = await _response_bytes(exported)
    assert openpyxl.load_workbook(io.BytesIO(payload)).active["F6"].value == "-"

    await import_excel(
        UploadFile(filename="empty-roundtrip.xlsx", file=io.BytesIO(payload)),
        series_name=None,
        db=db,
    )

    await db.refresh(value)
    assert value.current_config is None
    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0


@pytest.mark.asyncio
async def test_filtered_export_roundtrip_does_not_delete_omitted_items_or_models(db):
    await _seed_matrix(db)

    exported = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="1",
            model_ids="1",
        ),
        db,
    )
    payload = await _response_bytes(exported)
    exported_workbook = openpyxl.load_workbook(io.BytesIO(payload))
    assert exported_workbook["__VINNO_CONFIG_META__"].sheet_state == "veryHidden"
    await import_excel(
        UploadFile(filename="renamed-by-user.xlsx", file=io.BytesIO(payload)),
        series_name=None,
        db=db,
    )

    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0
    stored = (
        await db.execute(select(ConfigValue).order_by(ConfigValue.item_id, ConfigValue.model_id))
    ).scalars().all()
    assert [(value.item_id, value.model_id, value.current_config) for value in stored] == [
        (1, 1, "100-M1"),
        (1, 2, "100-M2"),
        (2, 1, "200-M1"),
        (2, 2, "200-M2"),
    ]


@pytest.mark.asyncio
async def test_external_workbook_without_metadata_keeps_full_sync_semantics(db):
    await _seed_matrix(db)
    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1", model_ids="1"),
        db,
    )
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))
    del workbook["__VINNO_CONFIG_META__"]

    await import_excel(_upload(workbook, "external.xlsx"), series_name=None, db=db)

    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [(draft.change_type, draft.item_id, draft.model_id) for draft in drafts] == [
        ("delete", 2, 1)
    ]


@pytest.mark.asyncio
async def test_unsupported_application_metadata_is_rejected_instead_of_full_sync(db):
    await _seed_matrix(db)
    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1", model_ids="1"),
        db,
    )
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))
    metadata = workbook["__VINNO_CONFIG_META__"]
    version_row = next(
        row
        for row in range(1, metadata.max_row + 1)
        if metadata.cell(row, 1).value == "version"
    )
    metadata.cell(version_row, 2, "999")

    for operation in (
        lambda: preview_import(_upload(workbook, "unsupported.xlsx"), db),
        lambda: import_excel(
            _upload(workbook, "unsupported.xlsx"),
            series_name=None,
            db=db,
        ),
    ):
        with pytest.raises(HTTPException, match="元数据") as error:
            await operation()
        assert error.value.status_code == 400
    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0


@pytest.mark.asyncio
async def test_preview_rejects_patch_model_scope_change_like_import(db):
    await _seed_matrix(db)
    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1", model_ids="1"),
        db,
    )
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))
    workbook.active["F2"] = "M2"

    with pytest.raises(HTTPException, match="机型范围已改变") as error:
        await preview_import(_upload(workbook, "changed-model.xlsx"), db)

    assert error.value.status_code == 400
    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0


@pytest.mark.asyncio
async def test_preview_rejects_patch_row_identity_change_like_import(db):
    await _seed_config(db, with_snapshot=True)
    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1", model_ids="1"),
        db,
    )
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))
    workbook.active["A6"] = "Changed identity"

    with pytest.raises(HTTPException, match="配置项身份与导出记录不一致") as error:
        await preview_import(_upload(workbook, "changed-identity.xlsx"), db)

    assert error.value.status_code == 400
    item = await db.get(ConfigItem, 1)
    assert item.rd_name == "Feature"


@pytest.mark.asyncio
async def test_preview_and_import_reject_row_appended_outside_patch_item_scope(db):
    await _seed_config(db, with_snapshot=True)
    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1", model_ids="1"),
        db,
    )
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))
    injected_row = workbook.active.max_row + 1
    for column, value in enumerate(
        ["Injected", "V2", "200", "新增", "Injected", "NEW", "-", "-", "-"],
        1,
    ):
        workbook.active.cell(injected_row, column, value)

    for operation in (
        lambda: preview_import(_upload(workbook, "injected.xlsx"), db),
        lambda: import_excel(
            _upload(workbook, "injected.xlsx"),
            series_name=None,
            db=db,
        ),
    ):
        with pytest.raises(HTTPException, match="配置项范围已改变") as error:
            await operation()
        assert error.value.status_code == 400

    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 1
    assert await db.scalar(select(func.count()).select_from(ConfigValue)) == 1
    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("item_ids", ["1,1", "1,2", "bad", "-1"])
async def test_preview_rejects_invalid_patch_item_id_scope_metadata(db, item_ids):
    await _seed_config(db, with_snapshot=True)
    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1", model_ids="1"),
        db,
    )
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))
    metadata = workbook["__VINNO_CONFIG_META__"]
    item_ids_row = next(
        row
        for row in range(1, metadata.max_row + 1)
        if metadata.cell(row, 1).value == "item_ids"
    )
    metadata.cell(item_ids_row, 2, item_ids)

    with pytest.raises(HTTPException, match="身份元数据") as error:
        await preview_import(_upload(workbook, "invalid-item-scope.xlsx"), db)

    assert error.value.status_code == 400
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 1


@pytest.mark.asyncio
async def test_header_only_patch_with_empty_item_scope_remains_valid(db):
    await _seed_config(db, with_snapshot=True)
    exported = await export_excel(
        ExportRequest(series_id=1, search="does-not-exist", model_ids="1"),
        db,
    )
    payload = await _response_bytes(exported)

    preview = await preview_import(
        UploadFile(filename="empty-scope.xlsx", file=io.BytesIO(payload)),
        db,
    )
    result = await import_excel(
        UploadFile(filename="empty-scope.xlsx", file=io.BytesIO(payload)),
        series_name=None,
        db=db,
    )

    assert preview["summary"]["total_items"] == 0
    assert result["details"][0]["items"] == 0
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 1
    assert await db.scalar(select(func.count()).select_from(ConfigValue)) == 1


@pytest.mark.asyncio
async def test_import_maps_recognized_row_three_labels_and_preserves_omitted_fields(db):
    await _seed_config(db, with_snapshot=True)
    workbook = _workbook(
        [("China", f"M//{SOURCE_UUID}")],
        labels=["研发状态", "当前配置"],
        values=["READY", "UPDATED"],
    )

    await import_excel(_upload(workbook), series_name=None, db=db)

    value = await db.scalar(select(ConfigValue).where(ConfigValue.item_id == 1))
    assert {field: getattr(value, field) for field in CONFIG_FIELDS} == {
        "final_config": "FINAL",
        "current_config": "UPDATED",
        "selection_config": "SELECT",
        "rd_status": "READY",
    }
    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [(draft.change_type, draft.field_name, draft.new_value) for draft in drafts] == [
        ("update", "rd_status", "READY"),
        ("update", "current_config", "UPDATED"),
    ]


@pytest.mark.asyncio
async def test_import_keeps_legacy_four_column_layout_without_valid_labels(db):
    await _seed_config(db)
    workbook = _workbook(
        [("China", f"M//{SOURCE_UUID}")],
        labels=None,
        values=["NEW FINAL", "NEW CURRENT", "NEW SELECT", "NEW DONE"],
    )

    await import_excel(_upload(workbook), series_name=None, db=db)

    value = await db.scalar(select(ConfigValue).where(ConfigValue.item_id == 1))
    assert {field: getattr(value, field) for field in CONFIG_FIELDS} == {
        "final_config": "NEW FINAL",
        "current_config": "NEW CURRENT",
        "selection_config": "NEW SELECT",
        "rd_status": "NEW DONE",
    }


@pytest.mark.asyncio
async def test_duplicate_cleanup_is_read_only_and_reports_candidates(db):
    db.add_all(
        [
            ProductSeries(id=1, name="Domestic"),
            ProductSeries(id=2, name="Overseas"),
            ProductModel(id=10, series_id=1, name="Shared"),
            ProductModel(id=11, series_id=1, name="Domestic only"),
            ProductModel(id=20, series_id=2, name="Shared"),
            ConfigItem(id=1, category="Optional Features", row_index=5, ipn="100"),
        ]
    )
    await db.flush()
    db.add_all(
        [
            ConfigValue(item_id=1, model_id=10, current_config="DOMESTIC"),
            ConfigValue(item_id=1, model_id=20, current_config="OVERSEAS"),
        ]
    )
    await db.commit()

    result = await cleanup_duplicate_models(db)

    assert result["deleted"] == []
    assert result["candidates"] == [
        {
            "model_name": "Shared",
            "instances": [
                {"model_id": 10, "series_id": 1, "series_name": "Domestic"},
                {"model_id": 20, "series_id": 2, "series_name": "Overseas"},
            ],
        }
    ]
    assert [
        (model.id, model.series_id, model.name)
        for model in (
            await db.execute(select(ProductModel).order_by(ProductModel.id))
        ).scalars()
    ] == [
        (10, 1, "Shared"),
        (11, 1, "Domestic only"),
        (20, 2, "Shared"),
    ]
    assert [
        (value.model_id, value.current_config)
        for value in (
            await db.execute(select(ConfigValue).order_by(ConfigValue.model_id))
        ).scalars()
    ] == [(10, "DOMESTIC"), (20, "OVERSEAS")]


@pytest.mark.asyncio
async def test_export_accepts_chinese_series_names_in_download_headers(db):
    from urllib.parse import unquote
    await _seed_config(db)
    series = await db.get(ProductSeries, 1)
    series.name = '回归测试-国内'
    await db.commit()
    response = await export_excel(ExportRequest(series_id=1), db)
    header = response.headers['content-disposition']
    header.encode('ascii')
    assert re.fullmatch(
        r"attachment; filename\*=UTF-8''Export_SpecExcel_回归测试-国内_\d{14}\.xlsx",
        unquote(header),
    )


@pytest.mark.asyncio
async def test_patch_roundtrip_reuses_exported_item_without_ipn(db):
    await _seed_config(db)
    item = await db.get(ConfigItem, 1)
    item.ipn = None
    await db.commit()

    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1", model_ids="1"),
        db,
    )
    payload = await _response_bytes(exported)
    await import_excel(
        UploadFile(filename="no-ipn.xlsx", file=io.BytesIO(payload)),
        series_name=None,
        db=db,
    )

    items = (await db.execute(select(ConfigItem).order_by(ConfigItem.id))).scalars().all()
    assert [(entry.id, entry.rd_name, entry.ipn) for entry in items] == [
        (1, "Feature", None)
    ]
    assert await db.scalar(select(func.count()).select_from(ConfigValue)) == 1


@pytest.mark.asyncio
async def test_no_ipn_patch_roundtrip_uses_published_snapshot_baseline(db):
    await _seed_config(db, with_snapshot=True)
    item = await db.get(ConfigItem, 1)
    item.ipn = None
    version = await db.scalar(select(ConfigVersion))
    snapshot = json.loads(version.snapshot_data)
    snapshot["items"][0].update(
        {
            "ipn": None,
            "row_index": 5,
            "rd_name": "Feature",
            "v_code": "V1",
            "zh_desc": "功能",
            "en_desc": "Feature",
        }
    )
    version.snapshot_data = json.dumps(snapshot)
    await db.commit()

    exported = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="1",
            model_ids="1",
            visible_fields="current_config",
        ),
        db,
    )
    payload = await _response_bytes(exported)
    await import_excel(
        UploadFile(filename="no-ipn-baseline.xlsx", file=io.BytesIO(payload)),
        series_name=None,
        db=db,
    )

    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0
    value = await db.scalar(select(ConfigValue).where(ConfigValue.item_id == 1))
    assert value.current_config == "CURRENT"


@pytest.mark.asyncio
async def test_full_import_creates_draft_for_new_no_ipn_pair(db):
    await _seed_config(db, with_snapshot=True)
    workbook = _workbook([("China", f"M//{SOURCE_UUID}")])
    worksheet = workbook.active
    for column, value in enumerate(
        ["New no IPN", "V2", None, "新功能", "New feature"],
        1,
    ):
        worksheet.cell(6, column, value)
    for column, value in enumerate(["NEW", "NEW", "NEW", "NEW"], 6):
        worksheet.cell(6, column, value)

    await import_excel(_upload(workbook), series_name=None, db=db)

    item = await db.scalar(select(ConfigItem).where(ConfigItem.rd_name == "New no IPN"))
    drafts = (
        await db.execute(
            select(ConfigDraft).where(
                ConfigDraft.item_id == item.id,
                ConfigDraft.model_id == 1,
            )
        )
    ).scalars().all()
    assert [(draft.change_type, draft.field_name) for draft in drafts] == [
        ("create", None)
    ]


@pytest.mark.asyncio
async def test_full_import_creates_delete_draft_for_omitted_no_ipn_pair(db):
    await _seed_config(db, with_snapshot=True)
    item = await db.get(ConfigItem, 1)
    item.ipn = None
    version = await db.scalar(select(ConfigVersion))
    snapshot = json.loads(version.snapshot_data)
    snapshot["items"][0].update(
        {
            "ipn": None,
            "row_index": 5,
            "rd_name": "Feature",
            "v_code": "V1",
            "zh_desc": "功能",
            "en_desc": "Feature",
        }
    )
    version.snapshot_data = json.dumps(snapshot)
    await db.commit()

    workbook = _workbook([("China", f"M//{SOURCE_UUID}")])
    for row in range(5, workbook.active.max_row + 1):
        for column in range(1, 10):
            workbook.active.cell(row, column).value = None
    await import_excel(_upload(workbook), series_name=None, db=db)

    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [(draft.change_type, draft.item_id, draft.model_id) for draft in drafts] == [
        ("delete", 1, 1)
    ]


@pytest.mark.asyncio
async def test_patch_rejects_recycled_item_id_metadata(db):
    await _seed_config(db)
    item = await db.get(ConfigItem, 1)
    item.ipn = None
    await db.commit()
    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1", model_ids="1"),
        db,
    )
    payload = await _response_bytes(exported)

    item.rd_name = "Recycled record"
    item.v_code = "OTHER"
    item.zh_desc = "另一条记录"
    item.en_desc = "Another record"
    await db.commit()

    with pytest.raises(HTTPException, match="配置项身份") as error:
        await import_excel(
            UploadFile(filename="stale-export.xlsx", file=io.BytesIO(payload)),
            series_name=None,
            db=db,
        )

    assert error.value.status_code == 400
    await db.refresh(item)
    assert item.rd_name == "Recycled record"


@pytest.mark.asyncio
async def test_patch_rejects_rows_moved_away_from_their_identity_metadata(db):
    await _seed_config(db)
    first = await db.get(ConfigItem, 1)
    first.ipn = None
    second = ConfigItem(
        id=2,
        category="Optional Features",
        row_index=6,
        rd_name="Second",
        v_code="V2",
        ipn=None,
        zh_desc="第二项",
        en_desc="Second",
    )
    db.add(second)
    await db.flush()
    db.add(ConfigValue(item_id=2, model_id=1, current_config="SECOND"))
    await db.commit()

    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1,2", model_ids="1"),
        db,
    )
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))
    worksheet = workbook.active
    first_row = [worksheet.cell(6, column).value for column in range(1, 10)]
    second_row = [worksheet.cell(7, column).value for column in range(1, 10)]
    for column, value in enumerate(second_row, 1):
        worksheet.cell(6, column, value)
    for column, value in enumerate(first_row, 1):
        worksheet.cell(7, column, value)

    with pytest.raises(HTTPException, match="配置项身份") as error:
        await import_excel(_upload(workbook, "moved-rows.xlsx"), series_name=None, db=db)

    assert error.value.status_code == 400
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 2


@pytest.mark.asyncio
async def test_patch_roundtrip_preserves_database_row_and_model_span(db):
    model, item = await _seed_config(db, with_snapshot=True)
    item.row_index = 100
    model.column_start = 20
    model.column_end = 23
    await db.commit()

    exported = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="1",
            model_ids="1",
            visible_fields="current_config",
        ),
        db,
    )
    payload = await _response_bytes(exported)
    await import_excel(
        UploadFile(filename="filtered.xlsx", file=io.BytesIO(payload)),
        series_name=None,
        db=db,
    )

    await db.refresh(item)
    await db.refresh(model)
    assert item.row_index == 100
    assert (model.column_start, model.column_end) == (20, 23)


@pytest.mark.asyncio
async def test_patch_rejects_model_outside_declared_export_scope(db):
    await _seed_config(db)
    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="1", model_ids="1"),
        db,
    )
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))
    workbook.active["F2"] = f"Injected//{OTHER_UUID}"

    with pytest.raises(HTTPException, match="机型范围") as error:
        await import_excel(_upload(workbook, "changed-model.xlsx"), series_name=None, db=db)

    assert error.value.status_code == 400
    assert await db.scalar(select(func.count()).select_from(ProductModel)) == 1


@pytest.mark.asyncio
async def test_reimport_reconciles_touched_draft_and_keeps_untouched_draft(db):
    await _seed_config(db, with_snapshot=True)

    async def import_current(value):
        workbook = _workbook(
            [("China", f"M//{SOURCE_UUID}")],
            labels=["当前配置"],
            values=[value],
        )
        await import_excel(_upload(workbook), series_name=None, db=db)

    await import_current("B")
    batch = await db.scalar(select(DraftBatch).where(DraftBatch.status == "draft"))
    db.add(
        ConfigDraft(
            series_id=1,
            batch_id=batch.id,
            change_type="update",
            item_id=1,
            model_id=1,
            field_name="rd_status",
            old_value="DONE",
            new_value="MANUAL",
        )
    )
    await db.commit()

    await import_current("C")
    drafts = (
        await db.execute(select(ConfigDraft).order_by(ConfigDraft.field_name))
    ).scalars().all()
    assert [
        (draft.field_name, draft.old_value, draft.new_value)
        for draft in drafts
    ] == [
        ("current_config", "CURRENT", "C"),
        ("rd_status", "DONE", "MANUAL"),
    ]

    await import_current("CURRENT")
    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [
        (draft.field_name, draft.old_value, draft.new_value)
        for draft in drafts
    ] == [("rd_status", "DONE", "MANUAL")]


@pytest.mark.asyncio
async def test_reimport_converts_delete_back_to_update_without_stale_draft(db):
    await _seed_config(db, with_snapshot=True)

    await import_excel(
        _upload(
            _workbook(
                [("China", f"M//{SOURCE_UUID}")],
                labels=list(CONFIG_FIELDS),
                values=["-", "-", "-", "-"],
            )
        ),
        series_name=None,
        db=db,
    )
    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [(draft.change_type, draft.field_name) for draft in drafts] == [
        ("delete", None)
    ]

    await import_excel(
        _upload(
            _workbook(
                [("China", f"M//{SOURCE_UUID}")],
                labels=list(CONFIG_FIELDS),
                values=["REVISED", "CURRENT", "SELECT", "DONE"],
            )
        ),
        series_name=None,
        db=db,
    )
    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [
        (draft.change_type, draft.field_name, draft.old_value, draft.new_value)
        for draft in drafts
    ] == [("update", "final_config", "FINAL", "REVISED")]


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["preview", "import"])
@pytest.mark.parametrize(
    ("existing_type", "desired_type", "with_snapshot", "values"),
    [
        ("delete", "create", False, ["FINAL", "CURRENT", "SELECT", "DONE"]),
        ("create", "delete", True, ["-", "-", "-", "-"]),
    ],
)
async def test_structural_reimport_replaces_opposite_draft_without_unique_conflict(
    db,
    operation,
    existing_type,
    desired_type,
    with_snapshot,
    values,
):
    await _seed_structural_draft(
        db,
        existing_type,
        with_snapshot=with_snapshot,
    )
    workbook = _workbook(
        [("China", f"M//{SOURCE_UUID}")],
        labels=list(CONFIG_FIELDS),
        values=values,
    )

    if operation == "preview":
        await preview_import(_upload(workbook, "structural-preview.xlsx"), db)
        expected_type = existing_type
    else:
        await import_excel(
            _upload(workbook, "structural-import.xlsx"),
            series_name=None,
            db=db,
        )
        expected_type = desired_type

    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [
        (draft.change_type, draft.item_id, draft.model_id, draft.field_name)
        for draft in drafts
    ] == [(expected_type, 1, 1, None)]


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["preview", "import"])
@pytest.mark.parametrize("existing_type", ["create", "delete"])
@pytest.mark.parametrize("imported_value", ["Y", "CURRENT"])
async def test_field_reimport_uses_business_key_and_preserves_baseline(
    db,
    operation,
    existing_type,
    imported_value,
):
    workbook = await _field_draft_patch(db, existing_type)
    workbook.active["F6"] = imported_value

    if operation == "preview":
        await preview_import(_upload(workbook, "field-preview.xlsx"), db)
    else:
        await import_excel(
            _upload(workbook, "field-import.xlsx"),
            series_name=None,
            db=db,
        )

    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    value = await db.scalar(
        select(ConfigValue).where(
            ConfigValue.item_id == 1,
            ConfigValue.model_id == 1,
        )
    )
    if operation == "preview":
        assert [
            (draft.change_type, draft.old_value, draft.new_value)
            for draft in drafts
        ] == [(existing_type, "CURRENT", "X")]
        assert value.current_config == "X"
    elif imported_value == "CURRENT":
        assert drafts == []
        assert value.current_config == "CURRENT"
    else:
        assert [
            (draft.change_type, draft.old_value, draft.new_value)
            for draft in drafts
        ] == [("update", "CURRENT", "Y")]
        assert value.current_config == "Y"


@pytest.mark.asyncio
async def test_reimport_removes_stale_create_when_pair_returns_to_empty(db):
    await _seed_config(db, with_snapshot=True)
    item = ConfigItem(
        id=2,
        category="Optional Features",
        row_index=6,
        rd_name="New pair",
        ipn="200",
    )
    db.add(item)
    await db.flush()
    db.add(
        ConfigValue(
            item_id=2,
            model_id=1,
            final_config="NEW",
            current_config="NEW",
            selection_config="NEW",
            rd_status="NEW",
        )
    )
    await db.commit()

    exported = await export_excel(
        ExportRequest(series_id=1, item_ids="2", model_ids="1"),
        db,
    )
    payload = await _response_bytes(exported)
    await import_excel(
        UploadFile(filename="new-pair.xlsx", file=io.BytesIO(payload)),
        series_name=None,
        db=db,
    )
    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [(draft.change_type, draft.item_id, draft.model_id) for draft in drafts] == [
        ("create", 2, 1)
    ]

    workbook = openpyxl.load_workbook(io.BytesIO(payload))
    for column in range(6, 10):
        workbook.active.cell(6, column, "-")
    await import_excel(_upload(workbook, "empty-pair.xlsx"), series_name=None, db=db)

    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0


@pytest.mark.asyncio
async def test_partial_patch_does_not_remove_create_draft_for_hidden_values(db):
    await _seed_config(db, with_snapshot=True)
    item = ConfigItem(
        id=2,
        category="Optional Features",
        row_index=6,
        rd_name="New pair",
        ipn="200",
    )
    db.add(item)
    await db.flush()
    db.add(
        ConfigValue(
            item_id=2,
            model_id=1,
            final_config="HIDDEN",
            current_config=None,
            selection_config=None,
            rd_status=None,
        )
    )
    await db.commit()

    full_export = await export_excel(
        ExportRequest(series_id=1, item_ids="2", model_ids="1"),
        db,
    )
    await import_excel(
        UploadFile(
            filename="create-pair.xlsx",
            file=io.BytesIO(await _response_bytes(full_export)),
        ),
        series_name=None,
        db=db,
    )
    partial_export = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="2",
            model_ids="1",
            visible_fields="current_config",
        ),
        db,
    )
    await import_excel(
        UploadFile(
            filename="partial-create-pair.xlsx",
            file=io.BytesIO(await _response_bytes(partial_export)),
        ),
        series_name=None,
        db=db,
    )

    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [(draft.change_type, draft.item_id, draft.model_id) for draft in drafts] == [
        ("create", 2, 1)
    ]


@pytest.mark.asyncio
async def test_current_view_export_uses_visible_columns_and_display_order(db):
    await _seed_config(db)
    db.add_all([
        ConfigItem(id=2, category="Optional Features", row_index=6, ipn="200", rd_name="Second item"),
        ProductModel(id=2, series_id=1, name="Other", sort_order=1),
        ConfigValue(item_id=1, model_id=2, selection_config="OTHER"),
    ])
    await db.commit()

    response = await export_excel(ExportRequest(
        series_id=1, model_ids="2,1", item_ids="2,1", visible_fields="selection_config",
        visible_item_fields=["ipn"],
    ), db)
    payload = await _response_bytes(response)
    workbook = openpyxl.load_workbook(io.BytesIO(payload))
    assert workbook.active.max_column == 3
    rows = list(workbook.active.values)
    assert rows[0] == ("IPN号", "China", "China")
    assert rows[1][1] == "Other"
    assert rows[2] == (None, "选型类别", "选型类别")
    assert rows[-2:] == [("200", "-", "-"), ("100", "OTHER", "SELECT")]
    assert "Second item" not in repr(rows)

    with pytest.raises(HTTPException, match="当前视图") as preview_error:
        await preview_import(UploadFile(filename="view.xlsx", file=io.BytesIO(payload)), db)
    assert preview_error.value.status_code == 400
    with pytest.raises(HTTPException, match="当前视图") as import_error:
        await import_excel(UploadFile(filename="view.xlsx", file=io.BytesIO(payload)), series_name=None, db=db)
    assert import_error.value.status_code == 400


@pytest.mark.asyncio
async def test_current_view_export_supports_hiding_all_item_columns(db):
    await _seed_config(db)
    response = await export_excel(ExportRequest(
        series_id=1, model_ids="1", item_ids="1", visible_fields="selection_config", visible_item_fields=[],
    ), db)
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(response)))
    assert workbook.active.max_column == 1
    assert workbook.active["A1"].value == "China"
    assert workbook.active["A5"].value == "SELECT"


@pytest.mark.asyncio
async def test_draft_export_keeps_truthful_cells_and_excludes_deleted_rows(db):
    await _seed_config(db, with_snapshot=True)
    value = await db.scalar(select(ConfigValue).where(ConfigValue.item_id == 1))
    value.current_config = "B"
    await db.commit()

    updated = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="1",
            model_ids="1",
            visible_fields="current_config",
            draft_changes=json.dumps(
                {
                    "1_1_current_config": {
                        "changeType": "update",
                        "oldValue": "CURRENT",
                        "newValue": "B",
                    }
                }
            ),
        ),
        db,
    )
    updated_workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(updated)))
    updated_cell = updated_workbook.active["F6"]
    assert updated_cell.value == "B"
    assert updated_cell.comment is not None
    assert "CURRENT" in updated_cell.comment.text

    deleted = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="1",
            model_ids="1",
            visible_fields="current_config",
            deleted_items=json.dumps(
                {"1_1": {"current_config": "CURRENT"}}
            ),
        ),
        db,
    )
    deleted_workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(deleted)))
    assert "Feature" not in [
        deleted_workbook.active.cell(row, 1).value
        for row in range(1, deleted_workbook.active.max_row + 1)
    ]
    metadata = deleted_workbook["__VINNO_CONFIG_META__"]
    item_ids_row = next(
        row
        for row in range(1, metadata.max_row + 1)
        if metadata.cell(row, 1).value == "item_ids"
    )
    assert metadata.cell(item_ids_row, 2).value in (None, "")


@pytest.mark.asyncio
async def test_mixed_deleted_pair_roundtrip_preserves_delete_draft_and_working_value(db):
    await _seed_matrix(db)
    batch = DraftBatch(id="mixed-delete", series_id=1, status="draft")
    db.add(batch)
    db.add(
        ConfigDraft(
            series_id=1,
            batch_id=batch.id,
            change_type="delete",
            item_id=1,
            model_id=1,
        )
    )
    await db.commit()
    before = await db.scalar(
        select(ConfigValue).where(
            ConfigValue.item_id == 1,
            ConfigValue.model_id == 1,
        )
    )
    before_fields = {field: getattr(before, field) for field in CONFIG_FIELDS}

    exported = await export_excel(
        ExportRequest(
            series_id=1,
            item_ids="1",
            model_ids="1,2",
            deleted_items=json.dumps({"1_1": before_fields}),
        ),
        db,
    )
    payload = await _response_bytes(exported)
    await import_excel(
        UploadFile(filename="mixed-delete.xlsx", file=io.BytesIO(payload)),
        series_name=None,
        db=db,
    )

    drafts = (await db.execute(select(ConfigDraft))).scalars().all()
    assert [(draft.change_type, draft.item_id, draft.model_id) for draft in drafts] == [
        ("delete", 1, 1)
    ]
    await db.refresh(before)
    assert {field: getattr(before, field) for field in CONFIG_FIELDS} == before_fields


@pytest.mark.asyncio
@pytest.mark.parametrize('metadata_key, invalid_json', [
    ('item_refs', '[]'), ('item_refs', 'null'), ('item_refs', '"invalid"'),
    ('item_refs', '42'), ('excluded_pairs', '{}'), ('excluded_pairs', 'null'),
])
async def test_patch_rejects_invalid_metadata_container_shapes(db, metadata_key, invalid_json):
    await _seed_config(db, with_snapshot=True)
    exported = await export_excel(ExportRequest(series_id=1, model_ids='1'), db)
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(exported)))
    sheet = workbook['__VINNO_CONFIG_META__']
    row = next(row for row in range(1, sheet.max_row + 1) if sheet.cell(row, 1).value == metadata_key)
    sheet.cell(row, 2, invalid_json)
    with pytest.raises(HTTPException) as exc_info:
        await import_excel(_upload(workbook, 'invalid-metadata.xlsx'), series_name=None, db=db)
    assert exc_info.value.status_code == 400
    assert await db.scalar(select(func.count()).select_from(ConfigItem)) == 1


@pytest.mark.asyncio
async def test_multi_series_export_archives_shared_single_series_workbooks(db):
    import zipfile

    await _seed_config(db)
    db.add_all([
        ProductSeries(id=2, name="Oversea/Scope"),
        ProductModel(id=2, series_id=2, name="Other", sort_order=0),
    ])
    await db.flush()
    db.add(ConfigValue(item_id=1, model_id=2, final_config="OTHER", current_config="HIDDEN"))
    await db.commit()
    response = await export_excel(ExportRequest(
        series_id=1, series_ids=[1, 2], model_ids="1,2", item_ids="1", visible_fields="final_config",
    ), db)
    assert response.media_type == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(await _response_bytes(response)))
    assert archive.namelist() == [
        "Export_SpecExcel_1_China.xlsx",
        "Export_SpecExcel_2_Oversea_Scope.xlsx",
    ]
    workbooks = [openpyxl.load_workbook(io.BytesIO(archive.read(name))) for name in archive.namelist()]
    assert [workbook.active.cell(1, 6).value for workbook in workbooks] == ["China", "Oversea/Scope"]
    assert [workbook.active.cell(6, 6).value for workbook in workbooks] == ["FINAL", "OTHER"]
    for workbook in workbooks:
        assert "__VINNO_CONFIG_META__" in workbook.sheetnames
        assert workbook.active.max_column == 6
        assert "HIDDEN" not in [cell.value for row in workbook.active for cell in row]
        preview = await preview_import(_upload(workbook, "archived.xlsx"), db)
        assert preview["summary"]["total_models"] == 1
    assert await db.scalar(select(func.count()).select_from(ConfigDraft)) == 0


@pytest.mark.asyncio
async def test_multi_series_current_view_is_one_workbook_with_side_by_side_models(db):
    await _seed_config(db)
    db.add_all([
        ProductSeries(id=2, name="Oversea"),
        ProductModel(id=2, series_id=2, name="M", sort_order=0),
        ProductModel(id=3, series_id=2, name="Other", sort_order=1),
    ])
    await db.flush()
    db.add_all([
        ConfigValue(item_id=1, model_id=2, selection_config="OVERSEA", current_config="HIDDEN"),
        ConfigValue(item_id=1, model_id=3, selection_config="OTHER"),
        ConfigItem(id=2, category="Optional Features", row_index=6, ipn="200", rd_name="Filtered out"),
    ])
    await db.commit()
    response = await export_excel(ExportRequest(
        series_id=2, series_ids=[2, 1], model_ids="3,1,2", item_ids="1",
        visible_fields="selection_config", visible_item_fields=["ipn"],
    ), db)
    assert response.media_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert response.headers["content-disposition"].endswith(".xlsx")
    workbook = openpyxl.load_workbook(io.BytesIO(await _response_bytes(response)))
    assert workbook.sheetnames == ["配置数据", "__VINNO_CONFIG_META__"]
    rows = list(workbook.active.values)
    assert rows[0] == ("IPN号", "Oversea", "Oversea", "China")
    assert rows[1][1:3] == ("Other", "M")
    assert rows[2] == (None, "选型类别", "选型类别", "选型类别")
    assert rows[-1] == ("100", "OTHER", "OVERSEA", "SELECT")
    assert len(rows) == 5


@pytest.mark.asyncio
async def test_export_explicit_series_subset_does_not_fall_back_to_legacy_series(db):
    await _seed_config(db)
    response = await export_excel(ExportRequest(series_id=999, series_ids=[1, 1], model_ids="1"), db)
    assert response.media_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.mark.asyncio
async def test_export_empty_explicit_series_scope_is_rejected(db):
    await _seed_config(db)
    with pytest.raises(HTTPException) as error:
        await export_excel(ExportRequest(series_id=1, series_ids=[]), db)
    assert error.value.status_code == 400


@pytest.mark.asyncio
async def test_multi_series_export_fails_as_a_whole_if_one_series_is_missing(db):
    await _seed_config(db)
    with pytest.raises(HTTPException) as error:
        await export_excel(ExportRequest(series_id=1, series_ids=[1, 999]), db)
    assert error.value.status_code == 404



@pytest.mark.asyncio
async def test_export_in_original_format_changes_managed_values_only(db):
    await _seed_config(db)
    original = _workbook([("China", f"Former M//{SOURCE_UUID}")], values=["OLD", "=1+1", None, "DONE"])
    sheet = original.active
    sheet.freeze_panes = "F5"
    sheet.column_dimensions["F"].width = 24
    sheet.row_dimensions[5].height = 29
    sheet["F5"].font = openpyxl.styles.Font(bold=True, color="FF123456")
    sheet["E5"] = "Original description"
    sheet["A6"] = "Optional peripherals"
    sheet["A7"] = "Unknown historical row"
    sheet["C7"] = "900"
    sheet["F7"] = "HISTORICAL"
    original.create_sheet("Notes")["A1"] = "Keep other sheets"
    upload = _upload(original)
    original_bytes = upload.file.getvalue()

    exported_bytes, unmatched, matched = await export_original_workbook(db, original_bytes, "source.xlsx", {1})
    assert matched == {1}
    assert unmatched == 1
    exported = openpyxl.load_workbook(io.BytesIO(exported_bytes))
    assert exported.sheetnames == original.sheetnames
    assert exported.active["F5"].value == "FINAL"
    assert exported.active["G5"].value == "=1+1"
    assert exported.active["H5"].value == "SELECT"
    assert exported.active["E5"].value == "Original description"
    assert exported.active["F7"].value == "HISTORICAL"
    assert exported.active["F5"].style_id == sheet["F5"].style_id
    assert exported.active["F5"].font.color.rgb == "FF123456"
    assert exported.active.merged_cells.ranges == sheet.merged_cells.ranges
    assert exported.active.freeze_panes == "F5"
    assert exported.active.column_dimensions["F"].width == 24
    assert exported.active.row_dimensions[5].height == 29
    assert exported["Notes"]["A1"].value == "Keep other sheets"
    with ZipFile(io.BytesIO(original_bytes)) as original_zip, ZipFile(io.BytesIO(exported_bytes)) as exported_zip:
        assert exported_zip.namelist() == original_zip.namelist()
        assert [
            path for path in original_zip.namelist()
            if original_zip.read(path) != exported_zip.read(path)
        ] == ["xl/worksheets/sheet1.xml"]


@pytest.mark.asyncio
async def test_original_export_retains_multi_series_layout_and_clears_pending_deletions(db):
    await _seed_config(db)
    db.add_all([
        ProductSeries(id=2, name="Overseas"),
        ProductModel(id=2, series_id=2, name="Other", sort_order=0),
        DraftBatch(id="pending", series_id=1, status="draft"),
    ])
    await db.flush()
    db.add_all([
        ConfigValue(item_id=1, model_id=2, final_config="OVERSEAS"),
        ConfigDraft(series_id=1, batch_id="pending", item_id=1, model_id=1, change_type="delete"),
    ])
    await db.commit()
    original = _workbook([("China", "M"), ("Overseas", "Other")], values=["OLD"] * 8)
    contents, _, _ = await export_original_workbook(db, _upload(original).file.getvalue(), "source.xlsx", {1, 2})
    exported = openpyxl.load_workbook(io.BytesIO(contents))
    assert list(exported.active.values)[0][5:10] == ("China", None, None, None, "Overseas")
    assert [exported.active.cell(5, c).value for c in range(6, 14)] == [
        None, None, None, None, "OVERSEAS", None, None, None,
    ]
    assert await db.scalar(select(ConfigValue.final_config).where(ConfigValue.model_id == 1)) == "FINAL"



@pytest.mark.asyncio
async def test_original_export_prunes_model_groups_and_rebases_native_excel_rules(db):
    from openpyxl.worksheet.datavalidation import DataValidation

    await _seed_config(db)
    db.add_all([
        ProductModel(id=2, series_id=1, name="B", sort_order=1),
        ProductModel(id=3, series_id=1, name="C", sort_order=2),
    ])
    await db.flush()
    db.add(ConfigValue(item_id=1, model_id=3, final_config="C UPDATED", rd_status="DONE"))
    await db.commit()
    original = _workbook([("China", "M"), ("China", "B"), ("China", "C")], values=["OLD"] * 12)
    sheet = original.active
    for columns in ("F1:I1", "J1:M1", "N1:Q1"):
        sheet.unmerge_cells(columns)
    sheet.merge_cells("F1:Q1")
    sheet["F1"].font = openpyxl.styles.Font(bold=True, color="FF223344")
    sheet["A6"] = "Probes"
    sheet["A7"] = "Another original row"
    sheet.column_dimensions.group("N", "Q", hidden=False)
    sheet.column_dimensions["N"].width = 21
    sheet.freeze_panes = "F4"
    validation = DataValidation(type="list", formula1='"X,O,Δ,#"')
    sheet.add_data_validation(validation)
    validation.add("F5:H7")
    validation.add("N5:P7")
    original.create_sheet("Instructions")["A1"] = "Keep"
    content = _upload(original).file.getvalue()

    output, _, _ = await export_original_workbook(db, content, "source.xlsx", {3})
    exported = openpyxl.load_workbook(io.BytesIO(output))
    result = exported.active
    assert result.max_column == 9
    assert result["F1"].value == "China"
    assert result["F1"].font.color.rgb == "FF223344"
    assert result["F2"].value == "C"
    assert [result.cell(5, column).value for column in range(6, 10)] == ["C UPDATED", None, None, "DONE"]
    assert sorted(map(str, result.merged_cells.ranges)) == ["F1:I1", "F2:I2"]
    assert result.freeze_panes == "F4"
    assert result.column_dimensions["F"].width == 21
    assert str(result.data_validations.dataValidation[0].sqref) == "F5:H7"
    assert result["A7"].value == "Another original row"
    with ZipFile(io.BytesIO(content)) as before, ZipFile(io.BytesIO(output)) as after:
        assert all(before.read(name) == after.read(name) for name in before.namelist() if name != "xl/worksheets/sheet1.xml")


@pytest.mark.asyncio
async def test_original_export_uses_exact_last_import_even_when_filename_is_reused(db, monkeypatch, tmp_path):
    archive = tmp_path / "originals"
    monkeypatch.setenv("CONFIG_IMPORT_ARCHIVE_ROOT", str(archive))
    for note in ("first original", "latest original"):
        workbook = _workbook([("China", "M")])
        workbook.create_sheet("Notes")["A1"] = note
        await import_excel(_upload(workbook, "source.xlsx"), series_name=None, db=db)
    assert len(list((archive / "workbooks").glob("*.xlsx"))) == 2
    model = await db.scalar(select(ProductModel))
    response = await import_export.export_original_excel(OriginalExportRequest(model_ids=[model.id]), db)
    assert re.search(r"Export_SpecExcel_\d{14}\.xlsx", response.headers["content-disposition"])
    exported = openpyxl.load_workbook(io.BytesIO(await _response_bytes(response)))
    assert exported["Notes"]["A1"].value == "latest original"


@pytest.mark.asyncio
async def test_original_export_reuses_historical_files_and_grouping(db, monkeypatch, tmp_path):
    monkeypatch.setenv("CONFIG_IMPORT_ARCHIVE_ROOT", str(tmp_path))
    await _seed_config(db)
    db.add_all([
        ProductSeries(id=2, name="Overseas"),
        ProductSeries(id=3, name="Third"),
        ProductModel(id=2, series_id=2, name="Other"),
        ProductModel(id=3, series_id=3, name="Third model"),
    ])
    await db.flush()
    db.add_all([
        ImportHistory(series_id=1, filename="shared.xlsx", status="success"),
        ImportHistory(series_id=2, filename="shared.xlsx", status="success"),
        ImportHistory(series_id=3, filename="other.xlsx", status="success"),
    ])
    await db.commit()
    for name, headers in (
        ("shared.xlsx", [("China", "M"), ("Overseas", "Other")]),
        ("other.xlsx", [("Third", "Third model")]),
    ):
        _workbook(headers, values=["OLD"] * (len(headers) * 4)).save(tmp_path / name)

    single = await import_export.export_original_excel(OriginalExportRequest(model_ids=[1, 2]), db)
    assert single.headers["content-type"].endswith("spreadsheetml.sheet")
    archive = await import_export.export_original_excel(OriginalExportRequest(model_ids=[2, 3]), db)
    with ZipFile(io.BytesIO(await _response_bytes(archive))) as files:
        assert len(files.namelist()) == 2
        model_headers = [
            openpyxl.load_workbook(io.BytesIO(files.read(name))).active["F2"].value
            for name in files.namelist()
        ]
        assert set(model_headers) == {"Other", "Third model"}


@pytest.mark.asyncio
async def test_original_export_never_substitutes_another_model_when_source_is_missing(db, tmp_path, monkeypatch):
    monkeypatch.setenv("CONFIG_IMPORT_ARCHIVE_ROOT", str(tmp_path))
    await _seed_config(db)
    with pytest.raises(HTTPException, match="未找到机型") as error:
        await import_export.export_original_excel(OriginalExportRequest(model_ids=[1]), db)
    assert error.value.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("multi", [False, True])
async def test_discard_removes_only_models_created_by_import_and_allows_reimport(db, multi):
    from app.api.drafts import batch_discard_drafts, discard_draft_batch
    from app.schemas.draft import BatchDiscardRequest

    await _seed_config(db, with_snapshot=True)
    db.add(ProductModel(id=2, series_id=1, name="Manual"))
    await db.commit()
    incoming = _workbook([("China", f"M//{OTHER_UUID}"), ("China", "Manual")],
                         values=["X"] * 8)
    await import_excel(_upload(incoming), db=db)
    await import_excel(_upload(incoming), db=db)
    await import_excel(_upload(_workbook([("China", "Extra")])), db=db)
    batch_id = await db.scalar(select(DraftBatch.id).where(DraftBatch.status == "draft"))
    assert await db.scalar(select(func.count()).select_from(ProductModel)) == 4
    from app.api.drafts import get_current_draft_batch
    batch = (await get_current_draft_batch(1, db))["batch"]
    assert set(batch["imported_model_ids"]) == set(await db.scalars(select(ProductModel.id))) - {1, 2}
    if multi:
        response = await batch_discard_drafts(BatchDiscardRequest(batch_ids=[batch_id]), db)
        assert response.discarded_count == 1, response
    else:
        await discard_draft_batch(batch_id, db)
    assert set(await db.scalars(select(ProductModel.id))) == {1, 2}
    assert list(await db.scalars(select(ProductModelIdentity.source_uuid))) == [SOURCE_UUID]
    assert (await db.execute(select(ConfigValue.model_id, ConfigValue.current_config))).all() == [(1, "CURRENT")]
    await import_excel(_upload(incoming), db=db)
    assert set(await db.scalars(select(ProductModelIdentity.source_uuid))) == {SOURCE_UUID, OTHER_UUID}


@pytest.mark.asyncio
async def test_import_discard_keeps_independently_referenced_model(db):
    from app.api.drafts import discard_draft_batch
    from app.models import ChangeLog
    from app.models.knowledge import KnowledgeConfigurationAnswerRevision

    await import_excel(_upload(_workbook([("China", "Linked"), ("China", "Temporary"),
                                          ("China", "Logged")], values=["X"] * 12)), db=db)
    batch_id = await db.scalar(select(DraftBatch.id))
    linked = await db.scalar(select(ProductModel.id).where(ProductModel.name == "Linked"))
    logged = await db.scalar(select(ProductModel.id).where(ProductModel.name == "Logged"))
    db.add(ChangeLog(series_id=1, model_id=logged, change_type="create"))
    db.add(KnowledgeConfigurationAnswerRevision(recipe="q", model_id=linked, payload_json="{}"))
    await db.commit()
    await discard_draft_batch(batch_id, db)
    assert set(await db.scalars(select(ProductModel.id))) == {linked, logged}


@pytest.mark.asyncio
async def test_partial_submission_keeps_only_published_imported_model_on_discard(db):
    from app.api.drafts import discard_draft_batch, submit_draft_batch
    from app.schemas.draft import DraftSubmitRequest

    await import_excel(_upload(_workbook([("China", "Keep"), ("China", "Discard")],
                                         values=["X"] * 8)), db=db)
    batch_id = await db.scalar(select(DraftBatch.id))
    keep = await db.scalar(select(ProductModel.id).where(ProductModel.name == "Keep"))
    await submit_draft_batch(batch_id, DraftSubmitRequest(model_ids=[keep]), db)
    await discard_draft_batch(batch_id, db)
    assert list(await db.scalars(select(ProductModel.id))) == [keep]
    assert list(await db.scalars(select(ConfigValue.model_id))) == [keep]


@pytest.mark.asyncio
async def test_discard_import_with_only_na_model(db):
    from app.api.drafts import discard_draft_batch, get_current_draft_batch

    workbook = _workbook([("China", "Temporary")], values=["N/A"] * 4)
    await import_excel(_upload(workbook), db=db)
    batch = (await get_current_draft_batch(1, db))["batch"]
    assert batch["total_count"] == 0
    assert batch["imported_model_count"] == 1
    assert batch["imported_model_ids"] == [await db.scalar(select(ProductModel.id))]
    await discard_draft_batch(batch["id"], db)
    assert await db.scalar(select(ProductModel.id)) is None


@pytest.mark.asyncio
async def test_original_export_latest_import_skips_absent_namesake_without_substitution(db):
    first = _workbook([("China", f"M//{SOURCE_UUID}"), ("China", f"M//{OTHER_UUID}")],
                      values=["X"] * 4 + ["O"] * 4)
    await import_excel(_upload(first), db=db)
    ids = dict((await db.execute(select(ProductModelIdentity.source_uuid, ProductModelIdentity.model_id))).all())
    latest = _workbook([("China", f"M//{OTHER_UUID}")], values=["O"] * 4)
    await import_excel(_upload(latest), db=db)
    selected = [ids[SOURCE_UUID], ids[OTHER_UUID], ids[SOURCE_UUID]]
    response = await import_export.export_original_excel(OriginalExportRequest(model_ids=selected), db)
    assert response.headers["x-skipped-model-count"] == "1"
    assert response.headers["x-skipped-model-ids"] == str(ids[SOURCE_UUID])
    sheet = openpyxl.load_workbook(io.BytesIO(await _response_bytes(response))).active
    assert sheet.max_column == 9
    assert sheet["F2"].value == f"M//{OTHER_UUID}"
    assert sheet["F5"].value == "O"
    with pytest.raises(HTTPException, match="均未匹配") as error:
        await import_export.export_original_excel(OriginalExportRequest(model_ids=[ids[SOURCE_UUID]]), db)
    assert error.value.status_code == 422


@pytest.mark.asyncio
async def test_original_export_omits_unmatched_workbooks_and_series_without_import(db):
    await import_excel(_upload(_workbook([("China", "M")]), "china.xlsx"), db=db)
    await import_excel(_upload(_workbook([("Other", "Old")]), "other.xlsx"), db=db)
    await import_excel(_upload(_workbook([("Other", "New")]), "other.xlsx"), db=db)
    db.add(ProductSeries(id=10, name="Manual"))
    await db.flush()
    db.add(ProductModel(id=10, name="Manual", series_id=10))
    await db.commit()
    ids = dict((await db.execute(select(ProductModel.name, ProductModel.id))).all())
    selected = [ids["M"], ids["Old"], ids["Manual"]]
    response = await import_export.export_original_excel(OriginalExportRequest(model_ids=selected), db)
    assert response.headers["content-type"].endswith("spreadsheetml.sheet")
    assert response.headers["x-skipped-model-count"] == "2"
    assert openpyxl.load_workbook(io.BytesIO(await _response_bytes(response))).active["F2"].value == "M"
