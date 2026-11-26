"""Discover and register product materials stored in the controlled Obsidian tree."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import mimetypes
from pathlib import Path
import re
import sqlite3


#: 受控材料的唯一规范根目录（真实 Obsidian 库，目录名含空格）。
#: 所有登记 / 迁移路径都必须由它派生——曾经三处各自硬编码该路径、其中两处漏掉
#: " Vault"，把登记写进了迁移时误建的旁支目录（见 knowledge_documents id=19/21）。
CONTROLLED_MATERIALS_ROOT = (
    Path.home() / "Projects" / "项目资料" / "Obsidian Vault" / "产品配置管理系统" / "受控材料"
)

CONTROLLED_PRODUCT_DIRECTORIES = {
    "说明书": ("manual", {".pdf", ".docx"}),
    "白皮书": ("whitepaper", {".pdf"}),
    "发布记录": ("release_note", {".pdf", ".docx"}),
}
SEMANTIC_VERSION_RE = re.compile(r"(?<!\d)(\d+\.\d+\.\d+)(?!\d)")
MANUAL_REVISION_RE = re.compile(r"(?<![A-Za-z0-9])(R\d+)(?!\d)", re.IGNORECASE)


class ControlledMaterialsRootError(ValueError):
    """受控材料根目录不可用：不存在，或不在真实 Obsidian 库内。"""


def validate_controlled_materials_root(root: str | Path) -> Path:
    """确认 root 位于真实 Obsidian 库内并返回它，否则抛错。

    迁移事故中误建的旁支目录（`~/Documents/` 下那个缺 `Vault` 的）具有完全合法的
    目录结构，只是名字不对；脚本会照样扫描并报告成功，把登记写进错误位置。这里
    要求根目录的某个祖先含 `.obsidian/`，把"扫错树还报成功"变成显式失败。

    只在命令行入口做这项校验：service 本身仍接受任意 root，便于测试与迁移。
    """

    resolved = Path(root).expanduser()
    if not resolved.is_dir():
        raise ControlledMaterialsRootError(f"受控材料根目录不存在：{resolved}")
    for candidate in (resolved, *resolved.parents):
        if (candidate / ".obsidian").is_dir():
            return resolved
    raise ControlledMaterialsRootError(
        f"{resolved} 不在 Obsidian 库内（向上未找到 .obsidian/ 目录）；"
        "请确认路径是否漏了 \" Vault\"，或指向了迁移时误建的旁支目录"
    )


@dataclass(frozen=True)
class ControlledMaterial:
    document_type: str
    title: str
    path: Path
    version: str | None
    market: str
    country: str | None
    product_series: str | None
    mime_type: str
    sha256: str


@dataclass(frozen=True)
class ControlledMaterialImportItem:
    path: Path
    document_type: str
    status: str
    document_id: int | None = None


@dataclass(frozen=True)
class ControlledMaterialImportResult:
    apply: bool
    items: tuple[ControlledMaterialImportItem, ...]
    counts: dict[str, int]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_model_label(value: str) -> str:
    cleaned = re.sub(r"[_\s]+", " ", value).strip(" _-")
    cleaned = re.sub(r"(?<=[A-Za-z])(?=[\u4e00-\u9fff])", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _product_series(document_type: str, file_name: str) -> str | None:
    stem = Path(file_name).stem
    if document_type == "whitepaper":
        label = _clean_model_label(stem.split("白皮书", 1)[0])
        if not label:
            return None
        if label.casefold().startswith("vinno"):
            return label
        match = re.match(r"^(\d+[A-Za-z]*)(.*)$", label)
        if match:
            suffix = _clean_model_label(match.group(2))
            return f"ULTIMUS {match.group(1)}" + (f" {suffix}" if suffix else "")
        return f"ULTIMUS {label}"

    if document_type == "release_note":
        folded = stem.casefold()
        if "ultimus" in folded:
            return "ULTIMUS 9E" if re.search(r"ultimus\s*9e", folded) else "ULTIMUS Series"
        if "v10" in folded:
            return "V10"
        if "v series" in folded or "v系列" in folded:
            return "V series"
        return None

    if document_type == "manual":
        if "ULTIMUS" in stem.upper():
            return "ULTIMUS Series"
        ezono = re.search(r"eZono\s*\d+", stem, re.IGNORECASE)
        if ezono:
            return ezono.group(0).replace(" ", "")
        vinno = re.search(
            r"VINNO\s+(.+?)(?:\s+Basic|\s+Advanced)",
            stem,
            re.IGNORECASE,
        )
        if vinno:
            models = re.sub(r"\s+Series$", "", vinno.group(1), flags=re.IGNORECASE)
            return f"VINNO {models.replace('_', '/')}"
    return None


def _version(document_type: str, file_name: str, product_series: str | None) -> str | None:
    semantic = SEMANTIC_VERSION_RE.search(file_name)
    if semantic:
        version = semantic.group(1)
        if product_series in {"V10", "V series"} and version.startswith("1.4."):
            version = f"1.14.{version.rsplit('.', 1)[1]}"
        return version
    if document_type == "manual":
        revision = MANUAL_REVISION_RE.search(file_name)
        if revision:
            return revision.group(1).upper()
    return None


def discover_controlled_product_materials(
    controlled_root: str | Path,
) -> list[ControlledMaterial]:
    """Discover supported product materials without changing files or the database."""

    root = Path(controlled_root).expanduser().resolve()
    materials: list[ControlledMaterial] = []
    for directory_name, (document_type, suffixes) in CONTROLLED_PRODUCT_DIRECTORIES.items():
        directory = root / directory_name
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if (
                not path.is_file()
                or path.name.startswith(".")
                or path.suffix.casefold() not in suffixes
            ):
                continue
            resolved = path.resolve()
            product_series = _product_series(document_type, resolved.name)
            materials.append(
                ControlledMaterial(
                    document_type=document_type,
                    title=resolved.stem,
                    path=resolved,
                    version=_version(document_type, resolved.name, product_series),
                    market="domestic",
                    country="CN",
                    product_series=product_series,
                    mime_type=mimetypes.guess_type(resolved.name)[0]
                    or "application/octet-stream",
                    sha256=_sha256(resolved),
                )
            )
    return sorted(materials, key=lambda material: str(material.path))


def document_identity_indexes(rows):
    """Use one physical-path/content/name identity rule for material importers."""
    return (
        {str(Path(row['file_path']).expanduser().resolve()): row for row in rows},
        {str(row['sha256']): row for row in rows if row['sha256']},
        {(str(row['document_type']), str(row['file_name'])): row for row in rows},
    )


def match_document_identity(path, digest, document_type, indexes):
    by_path, by_hash, by_name = indexes
    resolved = Path(path).expanduser().resolve()
    if str(resolved) in by_path:
        return 'same_path', by_path[str(resolved)]
    if digest in by_hash:
        return 'duplicate_content', by_hash[digest]
    if (document_type, resolved.name) in by_name:
        return 'name_conflict', by_name[(document_type, resolved.name)]
    return 'ready', None


def import_controlled_product_materials(
    database_path: str | Path,
    controlled_root: str | Path,
    *,
    apply: bool = False,
    materials: list[ControlledMaterial] | None = None,
) -> ControlledMaterialImportResult:
    """Plan or apply an idempotent import of controlled product materials."""

    materials = discover_controlled_product_materials(controlled_root) if materials is None else list(materials)
    resolved_root = Path(controlled_root).expanduser().resolve()
    for material in materials:
        path = material.path.expanduser().resolve()
        if not path.is_relative_to(resolved_root) or not path.is_file():
            raise ValueError("资料必须是受控目录中的现有文件")
        if _sha256(path) != material.sha256:
            raise ValueError("受控资料摘要已变化，请重新核对")
    counts: Counter[str] = Counter(scanned=len(materials), ready=0, inserted=0)
    items: list[ControlledMaterialImportItem] = []
    connection = sqlite3.connect(Path(database_path).expanduser().resolve())
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        if apply:
            connection.execute("BEGIN IMMEDIATE")
        rows = connection.execute(
            """
            SELECT id, document_type, file_name, file_path, sha256
            FROM knowledge_documents
            ORDER BY id
            """
        ).fetchall()
        indexes = document_identity_indexes(rows)
        by_path, by_hash, by_name = indexes

        for material in materials:
            path_text = str(material.path)
            status, existing = match_document_identity(material.path, material.sha256, material.document_type, indexes)
            if status == 'same_path':
                status = (
                    "unchanged"
                    if str(existing["sha256"] or "") == material.sha256
                    else "name_conflict"
                )
                document_id = int(existing["id"])
            elif existing is not None:
                document_id = int(existing['id'])
            else:
                status = "ready"
                document_id = None
                counts["ready"] += 1

            if status != "ready":
                counts[status] += 1

            if apply and status == "ready":
                cursor = connection.execute(
                    """
                    INSERT INTO knowledge_documents (
                        document_type, title, file_name, file_path, version,
                        market, country, product_series, mime_type, sha256,
                        source_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active')
                    """,
                    (
                        material.document_type,
                        material.title,
                        material.path.name,
                        path_text,
                        material.version,
                        material.market,
                        material.country,
                        material.product_series,
                        material.mime_type,
                        material.sha256,
                    ),
                )
                assert cursor.lastrowid is not None
                document_id = int(cursor.lastrowid)
                status = "inserted"
                counts["inserted"] += 1
                by_path[path_text] = connection.execute(
                    """
                    SELECT id, document_type, file_name, file_path, sha256
                    FROM knowledge_documents WHERE id = ?
                    """,
                    (document_id,),
                ).fetchone()
                by_hash[material.sha256] = by_path[path_text]
                by_name[(material.document_type, material.path.name)] = by_path[path_text]

            items.append(
                ControlledMaterialImportItem(
                    path=material.path,
                    document_type=material.document_type,
                    status=status,
                    document_id=document_id,
                )
            )

        if apply:
            connection.commit()
    except Exception:
        if apply:
            connection.rollback()
        raise
    finally:
        connection.close()

    return ControlledMaterialImportResult(
        apply=apply,
        items=tuple(items),
        counts=dict(counts),
    )
