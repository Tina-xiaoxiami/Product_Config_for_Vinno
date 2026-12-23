"""Read-only interface for the local competitor comparison service."""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.services.competitor_bridge import BridgeNotFound, battery_comparison, configuration_evidence, series_comparison
from app.services.knowledge_parameters import ParameterError, ParameterNotFound

router = APIRouter()
ORIGIN = 'http://127.0.0.1:3006'


@router.get('/battery')
async def battery(name: str = Query(..., min_length=1, max_length=200), db: AsyncSession = Depends(get_db)):
    try:
        return await battery_comparison(db, name)
    except BridgeNotFound as error:
        raise HTTPException(404, str(error)) from error
    except ParameterError as error:
        raise HTTPException(409, str(error)) from error


@router.get('/series')
async def series(name: str = Query(..., min_length=1, max_length=200), db: AsyncSession = Depends(get_db)):
    return await comparison_scope(db, name)


@router.get('/subseries')
async def subseries(name: str = Query(..., min_length=1, max_length=200), db: AsyncSession = Depends(get_db)):
    return await comparison_scope(db, name, subseries=True)


@router.get('/model')
async def representative_model(name: str = Query(..., min_length=1, max_length=200),
                               db: AsyncSession = Depends(get_db), documents_only: bool = False):
    return await comparison_scope(db, name, representative=True, documents_only=documents_only)


async def comparison_scope(db: AsyncSession, name: str, *, subseries: bool = False,
                           representative: bool = False, documents_only: bool = False):
    try:
        return await series_comparison(db, name, ORIGIN, subseries=subseries,
                                       representative=representative, documents_only=documents_only)
    except BridgeNotFound as error:
        raise HTTPException(404, str(error)) from error
    except ParameterError as error:
        raise HTTPException(409, str(error)) from error


@router.get('/configuration/{version_id}', response_class=HTMLResponse)
async def configuration(version_id: int, model_id: int = Query(..., gt=0),
                        field: str = Query(..., min_length=1, max_length=250), db: AsyncSession = Depends(get_db)):
    try:
        return HTMLResponse(await configuration_evidence(db, version_id, model_id, field),
                            headers={'Cache-Control':'no-store', 'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'"})
    except (BridgeNotFound, ParameterNotFound) as error:
        raise HTTPException(404, str(error)) from error
    except ParameterError as error:
        raise HTTPException(409, str(error)) from error
