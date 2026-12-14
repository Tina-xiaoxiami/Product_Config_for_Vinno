"""国内注册红线与产品策略查询 API。"""

import asyncio
import hashlib
import json
import mimetypes
import re
from pathlib import Path
import sqlite3
import tempfile

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.registration import (  # Ensure startup metadata includes history tables.
    OverseasRegistrationRelation,
    OverseasRegistrationSnapshot,
)
from app.schemas.knowledge import LocalFileOpenRequest, LocalFileOpenResult
from app.schemas.registration import (
    ConfiguredRegistrationModelList,
    RegistrationArtifactWorkbook,
    RegistrationMasterProbeList,
    RegistrationDifferenceSummary,
    RegistrationModelCatalog,
    RegistrationModelList,
    RegistrationPackageBase,
    RegistrationPackageEnableUpdate,
    RegistrationPackageList,
    RegistrationPackageMappingUpdate,
    RegistrationPackagePublishRequest,
    RegistrationPackageVersionItem,
    RegistrationPackageVersionList,
    RegistrationProbeStrategyList,
    OverseasRegistrationCountryList,
    OverseasRegistrationRelationList,
    OverseasRegistrationSnapshotList,
    OverseasRegistrationWorkbook,
    OverseasRegistrationDraftRequest,
    OverseasNameMappingCreate,
    OverseasNameMappingDeleteResult,
    OverseasNameMappingItem,
    OverseasNameMappingList,
    OverseasSeriesMappingCreate,
    OverseasSeriesMappingDeleteResult,
    OverseasSeriesMappingItem,
    OverseasSeriesMappingList,
)
from app.services.registration_file_preview import preview_certificate, preview_difference
from app.services.knowledge_sources import CitationSourceError, verified_original
from app.services.registration_packages import (
    get_registration_package_version_mapping_review,
    RegistrationPackageError,
    publish_registration_package_version,
    set_registration_package_enabled,
    stage_registration_package_draft,
    update_registration_package_version_mappings,
)
from app.services.registration_package_query import (
    get_registration_difference_summary,
    get_registration_package_artifact,
    get_registration_package_version,
    list_registration_package_versions,
    list_registration_packages,
)
from app.services.registration_query import (
    list_configured_registration_models,
    list_product_registration_probes,
    list_registration_model_catalog,
    list_registration_model_probes,
    list_registration_models,
)
from app.services.local_file_actions import (
    LocalOpenError,
    is_local_host,
    open_local_path,
)
from app.services.overseas_registration_history import (
    discard_overseas_registration_draft,
    list_overseas_registration_countries,
    list_overseas_registration_relations,
    list_overseas_registration_snapshots,
    publish_overseas_registration_snapshot,
    rebuild_overseas_registration_draft,
    stage_overseas_registration_snapshot,
)
from app.services.overseas_registration_comparison import (
    GroupedOverseasSnapshotComparison,
    OverseasRegistrationComparison,
    OverseasSnapshotComparison,
    RegistrationModelOption,
    SnapshotChange,
    compare_overseas_snapshots,
    compare_overseas_registrations,
    list_overseas_model_options,
    list_snapshot_comparison_models,
    list_ce_registration_relations,
    load_ce_reference,
)
from app.services.overseas_registration_tracking import OVERSEAS_SCOPE_PATTERN
from app.services.overseas_registration_preview import (
    build_overseas_registration_preview,
    match_overseas_registration_master_data,
    overseas_master_names,
)
from app.services.overseas_name_corrections import (
    apply_overseas_name_corrections,
    delete_overseas_name_mapping,
    list_overseas_name_mappings,
    save_overseas_name_mapping,
)
from app.services.overseas_row_overrides import (
    document_sha256,
    list_row_probe_overrides,
    row_probe_overrides_by_source,
)
from app.services.overseas_series_mappings import (
    delete_overseas_series_mapping,
    list_overseas_series_mappings,
    overseas_series_index,
    save_overseas_series_mapping,
)
from app.services.workbook_preview import (
    WorkbookPreviewError,
    read_workbook_preview,
)


router = APIRouter()


@router.get("/overseas/countries", response_model=OverseasRegistrationCountryList)
async def overseas_registration_countries(db: AsyncSession = Depends(get_db)):
    items = await list_overseas_registration_countries(db)
    return OverseasRegistrationCountryList(items=items, total=len(items))


@router.get("/overseas/relations", response_model=OverseasRegistrationRelationList)
async def overseas_registration_relations(
    country_code: str | None = Query(None, pattern=OVERSEAS_SCOPE_PATTERN),
    q: str | None = Query(None, max_length=200),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    model_key: list[str] = Query(default=[], max_length=600),
    db: AsyncSession = Depends(get_db),
):
    if country_code == "CE":
        try:
            result = await asyncio.to_thread(
                list_ce_registration_relations, query=q, model_keys=model_key, skip=skip, limit=limit,
            )
        except (OSError, ValueError) as error:
            raise HTTPException(status_code=409, detail="无法读取受控 CE 原件，请核对原件与版本") from error
        if result is None:
            raise HTTPException(status_code=404, detail="尚无受控 CE 原件")
        return result
    items, total = await list_overseas_registration_relations(
        db,
        country_code=country_code,
        query=q,
        skip=skip,
        limit=limit,
        model_keys=model_key,
    )
    return OverseasRegistrationRelationList(
        items=items, total=total, skip=skip, limit=limit
    )


@router.get("/overseas/models", response_model=list[RegistrationModelOption])
async def overseas_registration_model_options(
    include_ce: bool = False, db: AsyncSession = Depends(get_db),
):
    try:
        return await list_overseas_model_options(db, include_ce=include_ce)
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=409, detail="无法读取受控 CE 对比基准，请核对原件与版本") from error


@router.get("/overseas/comparison", response_model=OverseasRegistrationComparison)
async def overseas_registration_comparison(
    left: str = Query(pattern=OVERSEAS_SCOPE_PATTERN),
    right: str = Query(pattern=OVERSEAS_SCOPE_PATTERN),
    model_key: list[str] = Query(default=[], max_length=600),
    q: str | None = Query(None, max_length=200),
    db: AsyncSession = Depends(get_db),
):
    if left == right:
        raise HTTPException(status_code=422, detail="请选择两个不同的国家或地区")
    try:
        return await compare_overseas_registrations(db, left=left, right=right, model_keys=model_key, query=q)
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=409, detail="无法读取受控 CE 对比基准，请核对原件与版本") from error


@router.get("/overseas/ce-reference")
async def overseas_ce_reference():
    try:
        reference = await asyncio.to_thread(load_ce_reference)
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=409, detail="无法读取受控 CE 对比原件") from error
    if reference is None:
        raise HTTPException(status_code=404, detail="尚无受控 CE 对比原件")
    return FileResponse(reference[1], media_type="application/pdf")


@router.get(
    "/overseas/snapshots",
    response_model=OverseasRegistrationSnapshotList,
)
async def overseas_registration_snapshots(db: AsyncSession = Depends(get_db)):
    """列出海外注册快照（含草稿）：关系查询只认已发布快照，界面靠这里发现待发布草稿。"""

    items = await list_overseas_registration_snapshots(db)
    return OverseasRegistrationSnapshotList(items=items, total=len(items))


async def _overseas_snapshot_pair(
    baseline_id: int = Query(gt=0),
    target_id: int = Query(gt=0),
    db: AsyncSession = Depends(get_db),
) -> tuple[int, int]:
    if baseline_id == target_id:
        raise HTTPException(status_code=422, detail="请选择两个不同的快照")
    found = await db.scalars(
        select(OverseasRegistrationSnapshot.id).where(
            OverseasRegistrationSnapshot.id.in_((baseline_id, target_id))
        )
    )
    if len(found.all()) != 2:
        raise HTTPException(status_code=404, detail="选中的海外注册快照不存在")
    return baseline_id, target_id


@router.get("/overseas/snapshots/comparison/models", response_model=list[RegistrationModelOption])
async def overseas_snapshot_comparison_models(
    snapshot_ids: tuple[int, int] = Depends(_overseas_snapshot_pair),
    db: AsyncSession = Depends(get_db),
):
    return await list_snapshot_comparison_models(db, snapshot_ids)


@router.get("/overseas/snapshots/comparison", response_model=OverseasSnapshotComparison | GroupedOverseasSnapshotComparison)
async def overseas_snapshot_comparison(
    country_code: str | None = Query(None, pattern=OVERSEAS_SCOPE_PATTERN),
    country_key: list[str] = Query(default=[], max_length=100),
    model_key: list[str] = Query(default=[], max_length=600),
    change: SnapshotChange | None = None,
    grouped: bool = Query(False),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    snapshot_ids: tuple[int, int] = Depends(_overseas_snapshot_pair),
    db: AsyncSession = Depends(get_db),
):
    return await compare_overseas_snapshots(
        db, snapshot_ids=snapshot_ids, country_code=country_code,
        model_keys=model_key, change=change, skip=skip, limit=limit, grouped=grouped,
        country_keys=country_key,
    )


@router.get("/overseas/snapshots/{snapshot_id}/workbook", response_model=OverseasRegistrationWorkbook)
async def overseas_registration_workbook(
    snapshot_id: int,
    sheet: str | None = Query(None, min_length=1, max_length=31),
    row: int | None = Query(None, ge=1, le=1048576),
    db: AsyncSession = Depends(get_db),
):
    snapshot = (
        await db.execute(select(
            OverseasRegistrationSnapshot.source_document_id,
            OverseasRegistrationSnapshot.source_sha256,
        ).where(
            OverseasRegistrationSnapshot.id == snapshot_id,
            OverseasRegistrationSnapshot.status.in_(("active", "superseded")),
        ))
    ).one_or_none()
    if snapshot is None:
        raise HTTPException(status_code=404, detail="已发布的海外注册快照不存在")
    try:
        document, data = await verified_original(db, snapshot.source_document_id, snapshot.source_sha256)
        preview = await asyncio.to_thread(
            read_workbook_preview, data, file_name=document["file_name"], focus_sheet=sheet, focus_row=row,
        )
    except CitationSourceError as error:
        raise HTTPException(status_code=error.status, detail=str(error)) from error
    except WorkbookPreviewError as error:
        raise HTTPException(status_code=415, detail=str(error)) from error
    return OverseasRegistrationWorkbook(
        file_name=document["file_name"], source_sha256=snapshot.source_sha256, **preview,
    )


def _prepare_overseas_draft(database: Path, file_path: str):
    """解析原件 → 套用名称/系列映射与文档补录 → 匹配主数据；导入与重建共用同一条链。"""

    digest = document_sha256(file_path)
    override_items = list_row_probe_overrides(database, document_sha256=digest)
    preview = build_overseas_registration_preview(
        file_path,
        series_mappings=overseas_series_index(database),
        probe_overrides=row_probe_overrides_by_source(database, digest),
        # 留痕只写文档名（页码与机型族明细留在登记表里），免得痕迹长得没法看
        override_note="；".join(
            dict.fromkeys(
                re.split(r"第\s*\d+\s*页", item.source_note)[0].strip("：: （(")
                for item in override_items
            )
        ),
    )
    # 先套用「人工确认过的名称映射 + 纯标点差异自动纠正」，再匹配主数据，
    # 这样确认过一次的写法以后每份文件都自动沿用，不再重复问人。
    model_names, probe_names = overseas_master_names(database)
    preview = apply_overseas_name_corrections(
        preview,
        mappings=list_overseas_name_mappings(database),
        known_model_names=model_names,
        known_probe_names=probe_names,
    ).preview
    matches = match_overseas_registration_master_data(preview, database)
    return preview, matches


def _overseas_document_path(database: Path, source_document_id: int) -> str:
    connection = sqlite3.connect(database)
    try:
        connection.execute("PRAGMA query_only = ON")
        row = connection.execute(
            "SELECT file_path FROM knowledge_documents WHERE id = ?",
            (source_document_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise HTTPException(status_code=404, detail="受控海外注册材料不存在")
    return str(row[0])


@router.post("/overseas/snapshots/drafts")
async def create_overseas_registration_snapshot_draft(
    payload: OverseasRegistrationDraftRequest,
    db: AsyncSession = Depends(get_db),
):
    database = _database_path(db)
    file_path = _overseas_document_path(database, payload.source_document_id)

    def _stage_draft():
        preview, matches = _prepare_overseas_draft(database, file_path)
        return stage_overseas_registration_snapshot(
            database,
            preview=preview,
            matches=matches,
            source_document_id=payload.source_document_id,
        )

    try:
        return await asyncio.to_thread(_stage_draft)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/overseas/snapshots/{snapshot_id}/rebuild-draft")
async def rebuild_overseas_registration_snapshot_draft(
    snapshot_id: int,
    db: AsyncSession = Depends(get_db),
):
    """基于已发布快照重建一份新草稿：原件没变也能修订。

    已发布快照是冻结且唯一的，同一份原件再次导入只会复用它；这条路径让
    「解析代码或名称映射更新了、原件没变」也能重新解析出新的一版，
    等人工确认后再发布，旧快照在发布前保持可查询。
    """

    database = _database_path(db)
    connection = sqlite3.connect(database)
    try:
        connection.execute("PRAGMA query_only = ON")
        row = connection.execute(
            """
            SELECT document.file_path
            FROM overseas_registration_snapshots snapshot
            JOIN knowledge_documents document
              ON document.id = snapshot.source_document_id
            WHERE snapshot.id = ?
            """,
            (snapshot_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise HTTPException(status_code=404, detail="海外注册快照不存在")

    def _rebuild():
        preview, matches = _prepare_overseas_draft(database, str(row[0]))
        return rebuild_overseas_registration_draft(
            database,
            snapshot_id=snapshot_id,
            preview=preview,
            matches=matches,
        )

    try:
        return await asyncio.to_thread(_rebuild)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/overseas/name-mappings",
    response_model=OverseasNameMappingList,
)
async def overseas_name_mappings(db: AsyncSession = Depends(get_db)):
    """人工确认过的「原表写法 → 系统名称」映射；导入时自动套用。"""

    items = await asyncio.to_thread(list_overseas_name_mappings, _database_path(db))
    return OverseasNameMappingList(
        items=[OverseasNameMappingItem(**item.__dict__) for item in items],
        total=len(items),
    )


@router.post(
    "/overseas/name-mappings",
    response_model=OverseasNameMappingItem,
)
async def save_overseas_name_mapping_api(
    payload: OverseasNameMappingCreate,
    db: AsyncSession = Depends(get_db),
):
    try:
        saved = await asyncio.to_thread(
            save_overseas_name_mapping,
            _database_path(db),
            entity_type=payload.entity_type,
            source_name=payload.source_name,
            target_name=payload.target_name,
            confirmed_by=payload.confirmed_by,
            change_note=payload.change_note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return OverseasNameMappingItem(**saved.__dict__)


@router.delete(
    "/overseas/name-mappings",
    response_model=OverseasNameMappingDeleteResult,
)
async def delete_overseas_name_mapping_api(
    entity_type: str = Query(pattern="^(model|probe)$"),
    source_name: str = Query(min_length=1, max_length=200),
    db: AsyncSession = Depends(get_db),
):
    deleted = await asyncio.to_thread(
        delete_overseas_name_mapping,
        _database_path(db),
        entity_type=entity_type,
        source_name=source_name,
    )
    return OverseasNameMappingDeleteResult(deleted=deleted)


@router.get(
    "/overseas/series-mappings",
    response_model=OverseasSeriesMappingList,
)
async def overseas_series_mappings(db: AsyncSession = Depends(get_db)):
    """人工确认过的「系列 → 机型清单」；导入时自动展开。"""

    items = await asyncio.to_thread(list_overseas_series_mappings, _database_path(db))
    return OverseasSeriesMappingList(
        items=[
            OverseasSeriesMappingItem(
                source_name=item.source_name,
                target_models=list(item.target_models),
                confirmed_by=item.confirmed_by,
                change_note=item.change_note,
            )
            for item in items
        ],
        total=len(items),
    )


@router.post(
    "/overseas/series-mappings",
    response_model=OverseasSeriesMappingItem,
)
async def save_overseas_series_mapping_api(
    payload: OverseasSeriesMappingCreate,
    db: AsyncSession = Depends(get_db),
):
    try:
        saved = await asyncio.to_thread(
            save_overseas_series_mapping,
            _database_path(db),
            source_name=payload.source_name,
            target_models=payload.target_models,
            confirmed_by=payload.confirmed_by,
            change_note=payload.change_note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return OverseasSeriesMappingItem(
        source_name=saved.source_name,
        target_models=list(saved.target_models),
        confirmed_by=saved.confirmed_by,
        change_note=saved.change_note,
    )


@router.delete(
    "/overseas/series-mappings",
    response_model=OverseasSeriesMappingDeleteResult,
)
async def delete_overseas_series_mapping_api(
    source_name: str = Query(min_length=1, max_length=200),
    db: AsyncSession = Depends(get_db),
):
    deleted = await asyncio.to_thread(
        delete_overseas_series_mapping,
        _database_path(db),
        source_name=source_name,
    )
    return OverseasSeriesMappingDeleteResult(deleted=deleted)


@router.post("/overseas/snapshots/{snapshot_id}/publish")
async def publish_overseas_registration_snapshot_api(
    snapshot_id: int,
    payload: RegistrationPackagePublishRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        return await asyncio.to_thread(
            publish_overseas_registration_snapshot,
            _database_path(db),
            snapshot_id=snapshot_id,
            confirmed_by=payload.confirmed_by,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/overseas/snapshots/{snapshot_id}")
async def discard_overseas_registration_snapshot_draft(
    snapshot_id: int,
    db: AsyncSession = Depends(get_db),
):
    """放弃一份未发布的草稿（连它的关系、审核条目与修订记录）。"""

    try:
        return await asyncio.to_thread(
            discard_overseas_registration_draft,
            _database_path(db),
            snapshot_id=snapshot_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _database_path(db: AsyncSession) -> Path:
    bind = db.bind
    database = getattr(getattr(bind, "url", None), "database", None)
    if not database:
        raise HTTPException(status_code=500, detail="无法确定注册数据库路径")
    return Path(str(database)).resolve()


async def _save_upload(upload: UploadFile, directory: Path, fallback_name: str) -> Path:
    content = await upload.read()
    if not content:
        raise HTTPException(status_code=400, detail=f"{fallback_name}不能为空")
    if len(content) > 100 * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"{fallback_name}不能超过100MB")
    name = Path(upload.filename or fallback_name).name
    target = directory / name
    await asyncio.to_thread(target.write_bytes, content)
    return target


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@router.get("/packages", response_model=RegistrationPackageList)
async def registration_packages(
    country_code: str = Query("CN", pattern="^[A-Z]{2}$"),
    db: AsyncSession = Depends(get_db),
):
    items = await list_registration_packages(db, country_code=country_code)
    return RegistrationPackageList(items=items, total=len(items))


@router.patch(
    "/packages/{package_id}/enabled",
    response_model=RegistrationPackageBase,
)
async def update_registration_package_enabled(
    package_id: int,
    payload: RegistrationPackageEnableUpdate,
    db: AsyncSession = Depends(get_db),
):
    try:
        return await asyncio.to_thread(
            set_registration_package_enabled,
            _database_path(db),
            package_id=package_id,
            is_enabled=payload.is_enabled,
            updated_by=payload.updated_by,
        )
    except RegistrationPackageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/packages/file-preview")
async def preview_registration_package_file(
    kind: str = Form(...),
    file: UploadFile = File(...),
):
    if kind not in {"certificate", "difference"}:
        raise HTTPException(status_code=400, detail="未知文件类型")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ({".pdf"} if kind == "certificate" else {".xlsx", ".xlsm"}):
        raise HTTPException(status_code=400, detail="请选择对应格式的 PDF 或 Excel 文件")
    try:
        with tempfile.TemporaryDirectory(prefix="registration-preview-") as temporary:
            path = await _save_upload(file, Path(temporary), "registration" + suffix)
            parser = preview_certificate if kind == "certificate" else preview_difference
            return await asyncio.to_thread(parser, path)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"文件解析失败，请检查原件：{exc}") from exc


@router.post("/packages/drafts")
async def create_registration_package_draft(
    certificate: UploadFile = File(...),
    difference: UploadFile = File(...),
    country_code: str = Form("CN", pattern="^[A-Z]{2}$"),
    unit_code: str = Form(...),
    display_name: str = Form(...),
    product_series: str | None = Form(None),
    registration_number: str = Form(...),
    certificate_version: str | None = Form(None),
    difference_version: str | None = Form(None),
    confirmed_by: str = Form(...),
    change_note: str | None = Form(None),
    effective_date: str | None = Form(None),
    mappings_json: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
):
    try:
        mappings = None
        if mappings_json:
            raw_mappings = json.loads(mappings_json)
            mappings = {int(key): str(value) for key, value in raw_mappings.items()}
        with tempfile.TemporaryDirectory(prefix="registration-pair-") as temporary:
            directory = Path(temporary)
            certificate_path = await _save_upload(
                certificate, directory, "certificate.pdf"
            )
            difference_path = await _save_upload(
                difference, directory, "difference.xlsx"
            )
            return await asyncio.to_thread(
                stage_registration_package_draft,
                _database_path(db),
                country_code=country_code,
                unit_code=unit_code,
                display_name=display_name,
                product_series=product_series,
                registration_number=registration_number,
                certificate_path=certificate_path,
                difference_path=difference_path,
                certificate_version=certificate_version,
                difference_version=difference_version,
                confirmed_by=confirmed_by,
                change_note=change_note,
                effective_date=effective_date,
                product_model_mappings=mappings,
            )
    except (json.JSONDecodeError, TypeError, ValueError, RegistrationPackageError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/package-versions/{version_id}/mappings")
async def update_registration_package_mappings(
    version_id: int,
    payload: RegistrationPackageMappingUpdate,
    db: AsyncSession = Depends(get_db),
):
    try:
        return await asyncio.to_thread(
            update_registration_package_version_mappings,
            _database_path(db),
            version_id=version_id,
            product_model_mappings=payload.mappings,
        )
    except RegistrationPackageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/package-versions/{version_id}/mappings")
async def registration_package_mappings(
    version_id: int,
    db: AsyncSession = Depends(get_db),
):
    try:
        return await asyncio.to_thread(
            get_registration_package_version_mapping_review,
            _database_path(db),
            version_id=version_id,
        )
    except RegistrationPackageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/package-versions/{version_id}/publish")
async def publish_registration_package(
    version_id: int,
    payload: RegistrationPackagePublishRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        return await asyncio.to_thread(
            publish_registration_package_version,
            _database_path(db),
            version_id=version_id,
            confirmed_by=payload.confirmed_by,
        )
    except RegistrationPackageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/packages/{package_id}/versions",
    response_model=RegistrationPackageVersionList,
)
async def registration_package_versions(
    package_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await list_registration_package_versions(db, package_id=package_id)
    if result is None:
        raise HTTPException(status_code=404, detail="注册资料包不存在")
    return RegistrationPackageVersionList(**result)


@router.get(
    "/package-versions/{version_id}",
    response_model=RegistrationPackageVersionItem,
)
async def registration_package_version(
    version_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await get_registration_package_version(db, version_id=version_id)
    if result is None:
        raise HTTPException(status_code=404, detail="注册资料包版本不存在")
    return RegistrationPackageVersionItem(**result)


@router.get(
    "/package-versions/{version_id}/difference-summary",
    response_model=RegistrationDifferenceSummary,
)
async def registration_difference_summary(
    version_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await get_registration_difference_summary(db, version_id=version_id)
    if result is None:
        raise HTTPException(status_code=404, detail="注册资料包版本不存在")
    return RegistrationDifferenceSummary(**result)


async def _resolve_registration_artifact(
    db: AsyncSession, version_id: int, artifact_type: str
) -> tuple[dict, Path]:
    if artifact_type not in {"certificate", "difference"}:
        raise HTTPException(status_code=404, detail="注册原件类型不存在")
    artifact = await get_registration_package_artifact(
        db,
        version_id=version_id,
        artifact_type=artifact_type,
    )
    if artifact is None:
        raise HTTPException(status_code=404, detail="注册资料包版本不存在")
    path = Path(str(artifact["file_path"] or ""))
    if not path.is_absolute() or not path.is_file():
        raise HTTPException(status_code=410, detail="受控注册原件不存在")
    return artifact, path


@router.get("/package-versions/{version_id}/artifacts/{artifact_type}")
async def registration_package_artifact(
    version_id: int,
    artifact_type: str,
    db: AsyncSession = Depends(get_db),
):
    artifact, path = await _resolve_registration_artifact(db, version_id, artifact_type)
    digest = await asyncio.to_thread(_file_sha256, path)
    if digest != artifact["sha256"]:
        raise HTTPException(status_code=409, detail="受控注册原件哈希校验失败")
    media_type = artifact["mime_type"] or mimetypes.guess_type(path.name)[0]
    return FileResponse(
        path=path,
        media_type=media_type or "application/octet-stream",
        filename=artifact["file_name"] or path.name,
        content_disposition_type="inline",
    )


@router.get(
    "/package-versions/{version_id}/artifacts/{artifact_type}/sheets",
    response_model=RegistrationArtifactWorkbook,
)
async def registration_artifact_sheets(
    version_id: int,
    artifact_type: str,
    db: AsyncSession = Depends(get_db),
):
    """xlsx 原件的工作表预览：浏览器无法内嵌渲染 xlsx，改由应用读取后画表。"""

    artifact, path = await _resolve_registration_artifact(db, version_id, artifact_type)
    try:
        preview = await asyncio.to_thread(read_workbook_preview, path)
    except WorkbookPreviewError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    return RegistrationArtifactWorkbook(
        file_name=artifact["file_name"] or path.name,
        **preview,
    )


@router.post(
    "/package-versions/{version_id}/artifacts/{artifact_type}/open-locally",
    response_model=LocalFileOpenResult,
)
async def registration_artifact_open_locally(
    version_id: int,
    artifact_type: str,
    request: Request,
    payload: LocalFileOpenRequest = LocalFileOpenRequest(),
    db: AsyncSession = Depends(get_db),
):
    """用系统默认程序打开原件；仅限本机请求，路径只取自登记记录。"""

    if not is_local_host(request.client.host if request.client else None):
        raise HTTPException(status_code=403, detail="仅允许在本机打开受控原件")
    artifact, path = await _resolve_registration_artifact(db, version_id, artifact_type)
    try:
        await asyncio.to_thread(
            open_local_path, path, reveal=payload.mode == "reveal"
        )
    except LocalOpenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return LocalFileOpenResult(
        file_name=artifact["file_name"] or path.name,
        mode=payload.mode,
        file_path=str(path),
    )


@router.get("/configured-models", response_model=ConfiguredRegistrationModelList)
async def configured_registration_models(
    country_code: str = Query("CN", pattern="^[A-Z]{2}$"),
    include_disabled: bool = Query(False),
    db: AsyncSession = Depends(get_db),
):
    items = await list_configured_registration_models(
        db,
        country_code=country_code,
        include_disabled=include_disabled,
    )
    return ConfiguredRegistrationModelList(items=items, total=len(items))


@router.get("/models", response_model=RegistrationModelList)
async def registration_models(
    country_code: str = Query("CN", pattern="^[A-Z]{2}$"),
    q: str | None = Query(None, max_length=200),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_registration_models(
        db,
        country_code=country_code,
        query=q,
        skip=skip,
        limit=limit,
    )
    return RegistrationModelList(items=items, total=total, skip=skip, limit=limit)


@router.get("/model-catalog", response_model=RegistrationModelCatalog)
async def registration_model_catalog(
    country_code: str = Query("CN", pattern="^[A-Z]{2}$"),
    q: str | None = Query(None, max_length=200),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_registration_model_catalog(
        db, country_code=country_code, query=q, skip=skip, limit=limit
    )
    return RegistrationModelCatalog(items=items, total=total, skip=skip, limit=limit)


@router.get(
    "/models/{registration_model_id}/probes",
    response_model=RegistrationMasterProbeList,
)
async def registration_model_probes(
    registration_model_id: int,
    include_history: bool = Query(False),
    db: AsyncSession = Depends(get_db),
):
    result = await list_registration_model_probes(
        db,
        registration_model_id=registration_model_id,
        include_history=include_history,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="注册型号不存在")
    return RegistrationMasterProbeList(**result)


@router.get("/probes", response_model=RegistrationProbeStrategyList)
async def product_registration_probes(
    product_model_id: int = Query(..., ge=1),
    registration_package_id: int | None = Query(None, ge=1),
    q: str | None = Query(None, max_length=200),
    registration_status: str | None = Query(
        None,
        pattern="^(registered|unregistered)$",
    ),
    effective_status: str | None = Query(
        None,
        pattern="^(X|O|Δ|#|未定义)$",
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    result = await list_product_registration_probes(
        db,
        product_model_id=product_model_id,
        query=q,
        registration_status=registration_status,
        effective_status=effective_status,
        skip=skip,
        limit=limit,
        registration_package_id=registration_package_id,
    )
    if result is None:
        raise HTTPException(
            status_code=404,
            detail="产品型号尚未关联对应注册证及注册基础型号",
        )
    return RegistrationProbeStrategyList(**result)
