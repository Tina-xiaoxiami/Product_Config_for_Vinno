"""Ownership and reference checks for models created by an Excel draft."""
import json

from sqlalchemy import delete, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models import DraftBatch, ProductModel
from app.models.draft import DraftImportedModel
from app.models.knowledge import KnowledgeAnswerReview, KnowledgeConfigurationAnswerRevision
from app.models.probe import SeriesProbeConfigVersion
from app.models.product_model import ProductModelIdentity
from app.services.model_identity import active_model_filter


async def imported_model_ids(db: AsyncSession, batch_id: str) -> set[int]:
    return set(await db.scalars(select(DraftImportedModel.model_id).where(
        DraftImportedModel.batch_id == batch_id
    )))


async def release_imported_models(
    db: AsyncSession, batch_id: str, model_ids: set[int] | None = None,
) -> None:
    query = delete(DraftImportedModel).where(DraftImportedModel.batch_id == batch_id)
    if model_ids is not None:
        query = query.where(DraftImportedModel.model_id.in_(model_ids))
    await db.execute(query)


async def remove_unpublished_models(db: AsyncSession, batch: DraftBatch, snapshot: dict) -> int:
    """Run after restoring values and deleting this batch's drafts, in the same transaction."""
    ids = await imported_model_ids(db, batch.id)
    if not ids:
        return 0
    await release_imported_models(db, batch.id)
    ids.difference_update(int(model["id"]) for model in snapshot.get("models", []))
    if not ids:
        return 0

    # Check all model FKs (including other drafts) before allowing any CASCADE.
    # Source identities belong to the model itself. Some historical links lack FKs.
    columns = [KnowledgeConfigurationAnswerRevision.model_id]
    for table in Base.metadata.tables.values():
        if table is ProductModelIdentity.__table__:
            continue
        columns.extend(fk.parent for fk in table.foreign_keys if fk.column is ProductModel.__table__.c.id)
    references = union_all(*(select(col.label("model_id")) for col in columns)).subquery()
    refs = select(references.c.model_id).where(references.c.model_id.in_(ids)).distinct()
    ids.difference_update(await db.scalars(refs))
    for column in (SeriesProbeConfigVersion.model_ids, KnowledgeAnswerReview.model_ids_json,
                   ProductModelIdentity.historical_ids_json):
        for raw in await db.scalars(select(column).where(column != "[]")):
            ids.difference_update(map(int, json.loads(raw)))

    # Leave independently managed, retired or merged identities intact.
    ids = set(await db.scalars(select(ProductModel.id).where(
        ProductModel.series_id == batch.series_id, ProductModel.id.in_(ids),
        active_model_filter(), ProductModel.status == "生产中",
        ProductModel.description.is_(None), ProductModel.config_group.is_(None),
        ~ProductModel.id.in_(select(ProductModelIdentity.model_id).where(
            ProductModelIdentity.historical_ids_json != "[]"
        )),
    )))
    if ids:
        await db.execute(delete(ProductModelIdentity).where(ProductModelIdentity.model_id.in_(ids)))
        await db.execute(delete(ProductModel).where(ProductModel.id.in_(ids)))
    return len(ids)
