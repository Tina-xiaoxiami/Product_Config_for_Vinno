"""Archive one VINNO overseas registration workbook and stage its draft."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory


def workbook_rows(source):
    from app.services.registration_rules import normalize_business_name

    if source.suffix.casefold() == ".xls":
        import xlrd

        book = xlrd.open_workbook(source, on_demand=True)
        try:
            return {
                sheet.name: sum(
                    any(normalize_business_name(value) for value in sheet.row_values(row, 1, 3))
                    for row in range(1, sheet.nrows)
                )
                for sheet in book.sheets()
            }
        finally:
            book.release_resources()

    from openpyxl import load_workbook

    book = load_workbook(source, read_only=True, data_only=True)
    try:
        return {
            sheet.title: sum(
                any(normalize_business_name(value) for value in row)
                for row in sheet.iter_rows(min_row=2, min_col=2, max_col=3, values_only=True)
            )
            for sheet in book.worksheets
        }
    finally:
        book.close()


def archive_source(source, directory, digest, document_sha256):
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError(f"缺少受控注册跟踪表目录：{directory}")
    archive = directory / source.name
    if not archive.exists():
        with TemporaryDirectory(dir=directory) as staging:
            temporary = Path(staging) / source.name
            shutil.copyfile(source, temporary)
            if document_sha256(temporary) != digest:
                raise ValueError("复制期间原件发生变化")
            try:
                archive.hardlink_to(temporary)
            except FileExistsError:
                pass
    if archive.is_symlink() or document_sha256(archive) != digest:
        raise ValueError(f"受控目录已有同名但内容或路径不同的文件：{archive}")
    return archive


def open_readonly(database):
    return sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)


def run(source, project, preview_only):
    from dataclasses import replace

    sys.path.insert(0, str(project / "backend"))
    from app.api.registration import _prepare_overseas_draft
    from app.database import engine
    from app.services.controlled_material_import import (
        CONTROLLED_MATERIALS_ROOT,
        validate_controlled_materials_root,
    )
    from app.services.overseas_registration_history import (
        register_controlled_overseas_tracking_document,
        stage_overseas_registration_snapshot,
    )
    from app.services.overseas_row_overrides import document_sha256

    if source.suffix.casefold() not in {".xls", ".xlsx"}:
        raise ValueError("请提供 .xls 或 .xlsx 跟踪表")
    if engine.url.get_backend_name() != "sqlite" or not engine.url.database:
        raise ValueError("当前项目未配置本地 SQLite 库")
    database = Path(engine.url.database).resolve(strict=True)
    digest = document_sha256(source)
    expected = {sheet: rows for sheet, rows in workbook_rows(source).items() if rows}
    if preview_only:
        # The shared preparer can initialize lookup tables in older databases.
        with TemporaryDirectory(prefix="overseas-registration-") as staging:
            copy = Path(staging) / "preview.db"
            with closing(open_readonly(database)) as original, closing(sqlite3.connect(copy)) as backup:
                original.backup(backup)
            preview, _ = _prepare_overseas_draft(copy, str(source))
    else:
        preview, matches = _prepare_overseas_draft(database, str(source))
    parsed = Counter(record.sheet_name for record in preview.records)
    if parsed != expected or preview.source_sha256 != digest:
        raise ValueError(f"原件或工作表行数核对失败，原表 {expected}，解析 {dict(parsed)}")
    if not preview.snapshot_date or not preview.relations:
        raise ValueError("跟踪表需要文件名版次日期和可生成的已完成注册关系")

    with closing(open_readonly(database)) as connection:
        connection.row_factory = sqlite3.Row
        active = connection.execute(
            "SELECT id, snapshot_date, relation_count FROM overseas_registration_snapshots WHERE status = 'active'"
        ).fetchone()
        existing = connection.execute(
            """SELECT snapshot.id AS snapshot_id, snapshot.source_document_id, snapshot.status,
                      snapshot.relation_count, snapshot.country_count, snapshot.model_count,
                      snapshot.probe_count, document.file_path AS archive
               FROM overseas_registration_snapshots snapshot
               JOIN knowledge_documents document ON document.id = snapshot.source_document_id
               WHERE snapshot.source_sha256 = ?
               ORDER BY snapshot.status = 'draft' DESC, snapshot.revision DESC, snapshot.id DESC LIMIT 1""",
            (digest,),
        ).fetchone()
        competing = connection.execute(
            "SELECT id, source_file_name FROM overseas_registration_snapshots WHERE status = 'draft' AND source_sha256 <> ?",
            (digest,),
        ).fetchall()
        registered = connection.execute(
            "SELECT file_path, document_type, market FROM knowledge_documents WHERE sha256 = ?",
            (digest,),
        ).fetchall()

    report = {
        "source": str(source), "sha256": digest, "snapshot_date": preview.snapshot_date,
        "worksheet_rows": dict(parsed), "preview": preview.summary,
        "active": dict(active) if active else None,
    }
    if preview_only:
        return report
    if existing:
        retained = Path(existing["archive"])
        if document_sha256(retained) != digest:
            raise ValueError(f"已登记原件的哈希不一致：{retained}")
        return {**report, **dict(existing), "reused": True}
    if competing:
        raise ValueError(f"另有待处理草稿：{[dict(row) for row in competing]}")

    root = validate_controlled_materials_root(CONTROLLED_MATERIALS_ROOT)
    directory = root / "注册跟踪表"
    if registered:
        if len(registered) != 1:
            raise ValueError("同一原件哈希有多条材料登记")
        entry = registered[0]
        archive = Path(entry["file_path"])
        if (
            archive.resolve().parent != directory
            or archive.is_symlink()
            or entry["document_type"] != "registration_tracking"
            or entry["market"] != "overseas"
            or document_sha256(archive) != digest
        ):
            raise ValueError(f"已有材料登记与受控注册跟踪表不一致：{archive}")
    else:
        archive = archive_source(source, directory, digest, document_sha256)
    document = register_controlled_overseas_tracking_document(database, archive, controlled_root=root)
    staged = stage_overseas_registration_snapshot(
        database,
        preview=replace(preview, source_file=str(archive)),
        matches=matches,
        source_document_id=document["document_id"],
    )
    return {**report, **staged, "archive": str(archive), "source_document_id": document["document_id"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--project", type=Path, default=Path.home() / "Projects/产品配置管理系统")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    try:
        result = run(args.workbook.expanduser().resolve(strict=True), args.project.expanduser().resolve(), args.preview)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
