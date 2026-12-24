"""Keep the exact workbooks used for successful full configuration imports."""

from hashlib import sha256
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import BACKEND_ROOT
from app.models import ImportHistory, ProductModel
from app.services.controlled_material_import import CONTROLLED_MATERIALS_ROOT
from app.services.model_identity import active_model_filter


def _archive_root(db: AsyncSession) -> Path | None:
    override = os.environ.get("CONFIG_IMPORT_ARCHIVE_ROOT")
    if override:
        return Path(override).expanduser()
    engine = getattr(db.bind, "engine", db.bind)
    database = engine.url.database if engine is not None else None
    if not database or ":memory:" in database or database.startswith("file:"):
        return None
    path = Path(database).resolve()
    if path == BACKEND_ROOT / "product_config.db" and CONTROLLED_MATERIALS_ROOT.is_dir():
        return CONTROLLED_MATERIALS_ROOT / "配置导入原件"
    return path.parent / f"{path.stem}-config-import-originals"


def _history_reference(root: Path, history: ImportHistory) -> Path:
    key = f"{history.id}/{history.series_id}/{history.created_at.isoformat()}/{history.filename}"
    return root / "imports" / sha256(key.encode()).hexdigest()


def _replace_atomically(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        temporary = Path(pending.name)
        try:
            pending.write(content)
            pending.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def archive_config_import(db: AsyncSession, histories: list[ImportHistory], content: bytes) -> None:
    root = _archive_root(db)
    if root is None:
        return
    digest = sha256(content).hexdigest()
    path = root / "workbooks" / f"{digest}.xlsx"
    if not path.is_file():
        _replace_atomically(path, content)
    for history in histories:
        _replace_atomically(_history_reference(root, history), digest.encode())


def _source_for_history(root: Path, history: ImportHistory) -> tuple[Path, str] | None:
    name = history.filename.replace("\\", "/").rsplit("/", 1)[-1]
    if not name.lower().endswith(".xlsx"):
        return None
    pointer = _history_reference(root, history)
    if pointer.is_file():
        digest = pointer.read_text().strip()
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("导入原件的归档记录无效")
        source = root / "workbooks" / f"{digest}.xlsx"
        if not source.is_file():
            raise ValueError(f"归档里的原件「{name}」缺失")
        return source, name
    # Historical originals can be recovered by matching the exact imported filename.
    source = root / name
    return (source, name) if source.is_file() else None


async def resolve_config_import_sources(
    db: AsyncSession, model_ids: list[int],
) -> dict[tuple[Path, str], set[int]]:
    root = _archive_root(db)
    models = (await db.scalars(select(ProductModel).where(
        ProductModel.id.in_(model_ids), active_model_filter()
    ))).all()
    if len(models) != len(model_ids):
        raise ValueError("导出范围包含已停用或不存在的机型，请刷新后重试")
    if root is None:
        raise ValueError("系统未配置导入原件归档位置")
    histories = (await db.scalars(select(ImportHistory).where(
        ImportHistory.series_id.in_({model.series_id for model in models}),
        ImportHistory.status == "success",
    ).order_by(ImportHistory.id.desc()))).all()
    sources_by_series = {}
    for history in histories:
        if history.series_id not in sources_by_series:
            source = _source_for_history(root, history)
            if source is not None:
                sources_by_series[history.series_id] = source

    sources = {}
    for model in models:
        source = sources_by_series.get(model.series_id)
        if source is not None:
            sources.setdefault(source, set()).add(model.id)
    if not sources:
        raise ValueError("未找到机型对应系列的导入原件")
    return sources
