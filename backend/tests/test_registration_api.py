import hashlib
from pathlib import Path
import sqlite3
from unittest.mock import patch

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api import models, registration
from app.database import get_db
from app.services.registration_import import import_domestic_registration_workbook
from app.services.registration_migration import migrate_registration_schema
from app.services.registration_packages import migrate_existing_registration_package
from test_registration_import import _create_database, _write_registration_workbook
from test_registration_packages import (
    _create_database as _create_package_database,
    _materialize_baseline_projection,
)


async def _client_for(database_path):
    from app import database

    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    # Registration-import fixtures intentionally start with only the fields
    # their parser uses. The API lifespan also reads the complete item catalog.
    with sqlite3.connect(database_path) as connection:
        columns = {row[1] for row in connection.execute('PRAGMA table_info(config_items)')}
        for name, definition in [
            ('row_index', 'INTEGER NOT NULL DEFAULT 0'), ('rd_name', 'TEXT'),
            ('v_code', 'TEXT'), ('created_at', 'DATETIME'), ('updated_at', 'DATETIME'),
        ]:
            if columns and name not in columns:
                connection.execute(f'ALTER TABLE config_items ADD COLUMN {name} {definition}')
    # This harness bypasses main's lifespan; apply the same startup upgrades.
    with patch.object(database, "engine", engine):
        await database.init_db()
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app = FastAPI()
    app.include_router(registration.router, prefix="/api/registrations")
    app.include_router(models.router, prefix="/api/models")

    async def override_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    )
    return client, engine


def _activate_imported_package(database_path, workbook_path):
    workbook_path = Path(workbook_path)
    certificate_path = workbook_path.parent / "certificate.pdf"
    certificate_path.write_bytes(b"registration-certificate")
    workbook_sha = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    certificate_sha = hashlib.sha256(certificate_path.read_bytes()).hexdigest()
    connection = sqlite3.connect(database_path)
    connection.execute(
        """
        UPDATE knowledge_documents
        SET file_path = ?, sha256 = ? WHERE id = 1
        """,
        (str(workbook_path), workbook_sha),
    )
    connection.execute(
        """
        INSERT INTO knowledge_documents (
            id, document_type, title, file_name, file_path, sha256, version,
            market, country, product_series, mime_type, source_status
        ) VALUES (
            2, 'registration_certificate', 'V10注册证', 'certificate.pdf', ?, ?,
            '20260615', 'domestic', 'CN', 'V10', 'application/pdf', 'active'
        )
        """,
        (str(certificate_path), certificate_sha),
    )
    connection.commit()
    connection.close()
    return migrate_existing_registration_package(
        database_path,
        certificate_document_id=2,
        difference_document_id=1,
        import_batch_id=1,
        country_code="CN",
        unit_code="V10",
        display_name="V10系列国内注册",
        product_series="V10",
        registration_number="湘械注准20222062053",
        identity_source="registration_certificate",
        confirmed_by="baseline_migration",
    )


@pytest.mark.asyncio
async def test_registration_api_combines_redline_formal_strategy_and_current_auxiliary(tmp_path, monkeypatch):
    monkeypatch.setenv("WHITEPAPER_SUBSERIES_FILE", str(tmp_path / "subseries.json"))
    database_path = tmp_path / "product_config.db"
    workbook_path = tmp_path / "registration.xlsx"
    _create_database(database_path)
    _write_registration_workbook(workbook_path)
    migrate_registration_schema(database_path)
    import_domestic_registration_workbook(
        database_path,
        workbook_path,
        source_document_id=1,
    )
    _activate_imported_package(database_path, workbook_path)
    client, engine = await _client_for(database_path)

    async with client:
        models_response = await client.get(
            "/api/registrations/configured-models",
            params={"country_code": "CN"},
        )
        probes_response = await client.get(
            "/api/registrations/probes",
            params={"product_model_id": 2},
        )
        product_models_response = await client.get(
            "/api/models",
            params={"series_id": 1, "limit": 100},
        )
        subseries_response = await client.get("/api/models/subseries")
    await engine.dispose()

    assert models_response.status_code == 200
    assert [item["product_model_name"] for item in models_response.json()["items"]] == [
        "VINNO 10",
        "VINNO 10E",
        "VINNO 9",
        "VINNO 9_Private",
        "VINNO 9 综合版",
    ]
    assert models_response.json()["items"][-1] == {
        "product_model_id": 5,
        "product_model_name": "VINNO 9 综合版",
        "registration_model_id": 3,
        "registration_model_name": "VINNO 9",
        "mapping_type": "confirmed_derived",
        "channel_count": 128,
        "registration_package_id": 1,
        "registration_number": "湘械注准20222062053",
        "registration_package_name": "V10系列国内注册",
    }

    assert probes_response.status_code == 200
    assert product_models_response.status_code == 200
    assert all(item["sub_series"] == [] for item in product_models_response.json()["items"])
    assert subseries_response.status_code == 200
    assert subseries_response.json()["series"]
    assert {item["id"] for item in subseries_response.json()["catalog"] if item["series_id"] == 1} == {item["id"] for item in product_models_response.json()["items"]}
    vinno10e = next(
        item for item in product_models_response.json()["items"] if item["id"] == 2
    )
    assert vinno10e["registration_packages"] == [
        {
            "registration_package_id": 1,
            "country_code": "CN",
            "registration_number": "湘械注准20222062053",
            "registration_package_name": "V10系列国内注册",
            "registration_model_id": 2,
            "registration_model_name": "VINNO 10E",
            "mapping_type": "direct",
            "is_enabled": True,
        }
    ]
    body = probes_response.json()
    assert body["total_registrations"] == 1
    assert body["product_model_name"] == "VINNO 10E"
    registration = body["registrations"][0]
    assert registration["total"] == 3
    assert registration["summary"] == {
        "registered": 2,
        "unregistered": 1,
        "standard": 0,
        "optional": 0,
        "tender": 0,
        "undefined": 2,
        "auxiliary": 1,
        "conflicts": 0,
    }
    f2 = next(
        item for item in registration["items"] if item["probe_model"] == "F2-5C"
    )
    assert f2 == {
        "probe_id": 1,
        "probe_model": "F2-5C",
        "ipn": "1000530",
        "registration_status": "unregistered",
        "registration_symbol": "#",
        "selection_config": "未定义",
        "current_config": "X",
        "effective_status": "#",
        "status_source": "registration_redline",
        "strategy_is_formal": True,
        "current_config_note": "研发当前配置为 X，仅作备注，不参与判定",
        "conflict": False,
        "config_item_id": 10,
        "config_name": "F2-5C探头",
        "probe_master_id": 21,
        "probe_master_model": "F2-5C",
        "source_document_id": 1,
    }


@pytest.mark.asyncio
async def test_registration_api_filters_and_derived_models_keep_base_redline(tmp_path):
    database_path = tmp_path / "product_config.db"
    workbook_path = tmp_path / "registration.xlsx"
    _create_database(database_path)
    _write_registration_workbook(workbook_path)
    migrate_registration_schema(database_path)
    import_domestic_registration_workbook(
        database_path,
        workbook_path,
        source_document_id=1,
    )
    _activate_imported_package(database_path, workbook_path)
    client, engine = await _client_for(database_path)

    async with client:
        filtered = await client.get(
            "/api/registrations/probes",
            params={
                "product_model_id": 5,
                "q": "1000744",
                "registration_status": "unregistered",
                "effective_status": "#",
            },
        )
        registration_models = await client.get(
            "/api/registrations/models",
            params={"country_code": "CN", "q": "VINNO 10"},
        )
        empty_filtered = await client.get(
            "/api/registrations/probes",
            params={"product_model_id": 5, "q": "不存在的探头"},
        )
        missing = await client.get(
            "/api/registrations/probes",
            params={"product_model_id": 999},
        )
    await engine.dispose()

    assert filtered.status_code == 200
    assert filtered.json()["total_registrations"] == 1
    filtered_registration = filtered.json()["registrations"][0]
    assert filtered_registration["total"] == 1
    item = filtered_registration["items"][0]
    assert item["probe_model"] == "G1-4P"
    assert item["registration_status"] == "unregistered"
    assert item["effective_status"] == "#"
    assert item["current_config"] == "Δ"
    assert item["current_config_note"] == "研发当前配置为 Δ，仅作备注，不参与判定"
    assert registration_models.status_code == 200
    assert [item["model_name"] for item in registration_models.json()["items"]] == [
        "VINNO 10",
        "VINNO 10E",
    ]
    assert empty_filtered.status_code == 200
    assert empty_filtered.json()["registrations"][0]["items"] == []
    assert empty_filtered.json()["registrations"][0]["source_document_id"] == 1
    assert missing.status_code == 404
    assert missing.json()["detail"] == "产品型号尚未关联对应注册证及注册基础型号"


@pytest.mark.asyncio
async def test_registration_master_data_lists_source_rows_by_registration_model(tmp_path):
    database_path = tmp_path / "product_config.db"
    workbook_path = tmp_path / "registration.xlsx"
    _create_database(database_path)
    _write_registration_workbook(workbook_path)
    migrate_registration_schema(database_path)
    import_domestic_registration_workbook(
        database_path,
        workbook_path,
        source_document_id=1,
    )
    _activate_imported_package(database_path, workbook_path)
    client, engine = await _client_for(database_path)

    async with client:
        models = await client.get(
            "/api/registrations/models",
            params={"country_code": "CN", "q": "VINNO 10"},
        )
        model_id = models.json()["items"][0]["id"]
        probes = await client.get(f"/api/registrations/models/{model_id}/probes")
    await engine.dispose()

    assert probes.status_code == 200
    body = probes.json()
    assert body["registration_model_id"] == model_id
    assert body["country_code"] == "CN"
    assert body["model_name"] == "VINNO 10"
    assert body["total"] == 3
    first = body["items"][0]
    assert set(first) == {
        "matrix_id",
        "probe_id",
        "probe_model",
        "ipn",
        "registration_status",
        "config_item_id",
        "config_name",
        "probe_master_id",
        "probe_master_model",
        "source_document_id",
        "source_ref",
    }


@pytest.mark.asyncio
async def test_model_catalog_groups_certificates_and_includes_published_versions_without_model(tmp_path):
    database_path = tmp_path / "product_config.db"
    workbook_path = tmp_path / "registration.xlsx"
    _create_database(database_path)
    _write_registration_workbook(workbook_path)
    migrate_registration_schema(database_path)
    import_domestic_registration_workbook(database_path, workbook_path, source_document_id=1)
    initial = _activate_imported_package(database_path, workbook_path)

    with sqlite3.connect(database_path) as connection:
        old_scope_id = connection.execute(
            "SELECT id FROM registration_package_version_models WHERE version_id = ? AND normalized_name = 'vinno 10'",
            (initial["id"],),
        ).fetchone()[0]
        connection.execute("UPDATE registration_package_versions SET status = 'superseded' WHERE id = ?", (initial["id"],))
        other_package = connection.execute(
            """INSERT INTO registration_packages (country_code, unit_code, display_name, registration_number, is_enabled)
               VALUES ('CN', 'other', '另一张证书', 'CN-OTHER', 0)"""
        ).lastrowid

        def add_version(package_id, number, status, effective_date):
            return connection.execute(
                """
                INSERT INTO registration_package_versions (
                    package_id, version_no, status, effective_date, published_at,
                    certificate_document_id, certificate_sha256, difference_document_id, difference_sha256,
                    import_batch_id, snapshot_hash, pair_hash, diff_json, model_count, probe_count, matrix_count
                )
                SELECT ?, ?, ?, ?, ?, certificate_document_id, certificate_sha256,
                    difference_document_id, difference_sha256, import_batch_id, snapshot_hash, ?, '{}', 0, 0, 0
                FROM registration_package_versions WHERE id = ?
                """,
                (package_id, number, status, effective_date, effective_date, f"{package_id}-{number}", initial["id"]),
            ).lastrowid

        current_id = add_version(initial["package_id"], 2, "active", "2026-01-01")
        other_id = add_version(other_package, 1, "active", "2026-12-01")
        add_version(initial["package_id"], 3, "draft", "2026-12-11")
        connection.execute(
            """
            INSERT INTO registration_package_version_models
                (version_id, registration_model_id, model_name, normalized_name, channel_count)
            SELECT ?, registration_model_id, model_name, normalized_name, channel_count
            FROM registration_package_version_models WHERE id = ?
            """,
            (other_id, old_scope_id),
        )

    client, engine = await _client_for(database_path)
    async with client:
        response = await client.get(
            "/api/registrations/model-catalog", params={"q": "ＶＩＮＮＯ １０", "limit": 1}
        )
        historical_endpoint = f"/api/registrations/models/{old_scope_id}/probes"
        old_default = await client.get(historical_endpoint)
        old_probes = await client.get(historical_endpoint, params={"include_history": "true"})
    await engine.dispose()

    assert response.status_code == 200
    assert response.json()["total"] == 2
    model, = response.json()["items"]
    assert model["model_key"] == "vinno 10"
    assert [scope["version_id"] for scope in model["scopes"]] == [current_id, other_id, initial["id"]]
    assert model["scopes"][0]["registration_model_id"] is None
    assert model["scopes"][1]["is_enabled"] is False
    assert old_default.status_code == 404
    assert old_probes.status_code == 200
    assert old_probes.json()["total"] == 3


@pytest.mark.asyncio
async def test_registration_difference_summary_matches_original_compact_table(tmp_path):
    database_path = tmp_path / "product_config.db"
    workbook_path = tmp_path / "registration.xlsx"
    _create_database(database_path)
    _write_registration_workbook(workbook_path)
    migrate_registration_schema(database_path)
    import_domestic_registration_workbook(
        database_path,
        workbook_path,
        source_document_id=1,
    )
    package = _activate_imported_package(database_path, workbook_path)
    client, engine = await _client_for(database_path)

    async with client:
        response = await client.get(
            f"/api/registrations/package-versions/{package['id']}/difference-summary"
        )
        missing = await client.get(
            "/api/registrations/package-versions/999/difference-summary"
        )
    await engine.dispose()

    assert response.status_code == 200
    body = response.json()
    assert body["version_id"] == package["id"]
    assert body["total_models"] == 3
    assert body["total_probes"] == 3
    # 差异对象口径：全部适用/存在差异按探头统计，而不是按机型
    # （F2-5C 被 VINNO 10E 排除、G1-4P 与 F4-9E 被 VINNO 9 排除，三把探头均有差异）
    assert body["all_applicable_probes"] == 0
    assert body["different_probes"] == 3
    assert body["models"] == [
        {
            "registration_model_id": body["models"][0]["registration_model_id"],
            "model_name": "VINNO 10",
            "channel_count": 128,
            "registered_count": 3,
            "unregistered_count": 0,
            "unregistered_probes": [],
        },
        {
            "registration_model_id": body["models"][1]["registration_model_id"],
            "model_name": "VINNO 10E",
            "channel_count": 128,
            "registered_count": 2,
            "unregistered_count": 1,
            "unregistered_probes": [
                {"probe_model": "F2-5C", "ipn": "1000530"}
            ],
        },
        {
            "registration_model_id": body["models"][2]["registration_model_id"],
            "model_name": "VINNO 9",
            "channel_count": 128,
            "registered_count": 1,
            "unregistered_count": 2,
            "unregistered_probes": [
                {"probe_model": "G1-4P", "ipn": "1000744"},
                {"probe_model": "F4-9E", "ipn": "1000784"},
            ],
        },
    ]
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_product_query_only_uses_registration_certificate_mapped_to_model(tmp_path):
    database_path = tmp_path / "product_config.db"
    workbook_path = tmp_path / "registration.xlsx"
    _create_database(database_path)
    _write_registration_workbook(workbook_path)
    migrate_registration_schema(database_path)
    import_domestic_registration_workbook(
        database_path,
        workbook_path,
        source_document_id=1,
    )
    package = _activate_imported_package(database_path, workbook_path)
    client, engine = await _client_for(database_path)

    connection = sqlite3.connect(database_path)
    mapped_package_id = connection.execute(
        """
        SELECT registration_package_id
        FROM product_registration_model_links WHERE product_model_id = 2
        """
    ).fetchone()[0]
    assert mapped_package_id == package["package_id"]
    connection.execute(
        "UPDATE product_registration_model_links SET registration_package_id = NULL "
        "WHERE product_model_id = 2"
    )
    connection.commit()
    connection.close()

    async with client:
        unmapped = await client.get(
            "/api/registrations/probes",
            params={"product_model_id": 2},
        )
    await engine.dispose()

    assert unmapped.status_code == 404
    assert unmapped.json()["detail"] == "产品型号尚未关联对应注册证及注册基础型号"


def test_legacy_country_wide_import_is_blocked_after_certificate_is_active(tmp_path):
    database_path = tmp_path / "product_config.db"
    workbook_path = tmp_path / "registration.xlsx"
    _create_database(database_path)
    _write_registration_workbook(workbook_path)
    migrate_registration_schema(database_path)
    import_domestic_registration_workbook(
        database_path,
        workbook_path,
        source_document_id=1,
    )
    _activate_imported_package(database_path, workbook_path)

    with pytest.raises(ValueError, match="已有生效注册证"):
        import_domestic_registration_workbook(
            database_path,
            workbook_path,
            source_document_id=1,
        )


@pytest.mark.asyncio
async def test_registration_api_lists_paired_material_history_and_both_originals(tmp_path):
    database_path = tmp_path / "packages.db"
    _create_package_database(database_path)
    _materialize_baseline_projection(database_path)
    recorded = migrate_existing_registration_package(
        database_path,
        country_code="CN",
        unit_code="V10",
        display_name="V10系列国内注册",
        product_series="V10",
        certificate_document_id=25,
        difference_document_id=24,
        import_batch_id=1,
        registration_number="湘械注准20222062053",
        identity_source="registration_certificate",
        confirmed_by="baseline_migration",
        change_note="现有数据基线",
    )
    connection = sqlite3.connect(database_path)
    connection.execute(
        """
        INSERT INTO registration_package_version_documents (
            version_id, document_id, role, sort_order
        ) VALUES (?, 27, 'original_certificate', 0)
        """,
        (recorded["id"],),
    )
    connection.commit()
    connection.close()
    client, engine = await _client_for(database_path)

    async with client:
        packages = await client.get(
            "/api/registrations/packages",
            params={"country_code": "CN"},
        )
        versions = await client.get(
            f"/api/registrations/packages/{recorded['package_id']}/versions"
        )
        detail = await client.get(
            f"/api/registrations/package-versions/{recorded['id']}"
        )
        missing = await client.get("/api/registrations/package-versions/999")
        certificate_preview = await client.get(
            f"/api/registrations/package-versions/{recorded['id']}/artifacts/certificate"
        )
    await engine.dispose()

    assert packages.status_code == 200
    assert packages.json()["total"] == 1
    package = packages.json()["items"][0]
    assert package["unit_code"] == "V10"
    assert package["registration_number"] == "湘械注准20222062053"
    assert package["current_version"]["version_no"] == 1
    assert package["current_version"]["status"] == "active"

    assert versions.status_code == 200
    assert versions.json()["package"]["display_name"] == "V10系列国内注册"
    assert len(versions.json()["items"]) == 1
    assert detail.status_code == 200
    body = detail.json()
    assert body["diff"]["kind"] == "baseline"
    assert body["change_note"] == "现有数据基线"
    assert body["certificate"] == {
        "document_id": 25,
        "title": "V10注册变更",
        "version": "20260615",
        "sha256": body["certificate"]["sha256"],
        "preview_url": (
            f"/api/registrations/package-versions/{recorded['id']}"
            "/artifacts/certificate"
        ),
    }
    assert body["difference"] == {
        "document_id": 24,
        "title": "V10差异表",
        "version": "20250729",
        "sha256": body["difference"]["sha256"],
        "preview_url": (
            f"/api/registrations/package-versions/{recorded['id']}"
            "/artifacts/difference"
        ),
    }
    assert body["supporting_documents"] == [
        {
            "document_id": 27,
            "title": "V10注册变更第二版",
            "version": "20260801",
            "sha256": body["supporting_documents"][0]["sha256"],
            "preview_url": "/api/knowledge/documents/27/preview",
            "role": "original_certificate",
        }
    ]
    assert certificate_preview.status_code == 200
    assert certificate_preview.content == b"certificate-v1"
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_registration_api_stages_pair_reviews_mapping_and_publishes(tmp_path):
    database_path = tmp_path / "product_config.db"
    workbook_path = tmp_path / "registration.xlsx"
    _create_database(database_path)
    _write_registration_workbook(workbook_path)
    migrate_registration_schema(database_path)
    client, engine = await _client_for(database_path)

    async with client:
        staged = await client.post(
            "/api/registrations/packages/drafts",
            data={
                "country_code": "CN",
                "unit_code": "V10-API",
                "display_name": "V10 API 注册",
                "product_series": "V10",
                "registration_number": "TEST-CN-API",
                "certificate_version": "20260902",
                "difference_version": "20260902",
                "confirmed_by": "product_owner",
            },
            files={
                "certificate": (
                    "certificate.pdf",
                    b"%PDF-1.4 registration certificate",
                    "application/pdf",
                ),
                "difference": (
                    "difference.xlsx",
                    workbook_path.read_bytes(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
            },
        )
        assert staged.status_code == 200, staged.text
        draft = staged.json()
        assert draft["status"] == "draft"
        assert draft["mapping_count"] == 5
        assert draft["mappings"][0]["product_model_name"] == "VINNO 10"
        resumed = await client.get(
            f"/api/registrations/package-versions/{draft['id']}/mappings"
        )
        assert resumed.status_code == 200, resumed.text
        assert len(resumed.json()["mappings"]) == 5
        published = await client.post(
            f"/api/registrations/package-versions/{draft['id']}/publish",
            json={"confirmed_by": "product_owner"},
        )
        disabled = await client.patch(
            f"/api/registrations/packages/{draft['package_id']}/enabled",
            json={"is_enabled": False, "updated_by": "product_owner"},
        )
        packages = await client.get(
            "/api/registrations/packages",
            params={"country_code": "CN"},
        )
        configured = await client.get(
            "/api/registrations/configured-models",
            params={"country_code": "CN"},
        )
    await engine.dispose()

    assert published.status_code == 200, published.text
    assert published.json()["status"] == "active"
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["is_enabled"] is False
    assert packages.status_code == 200, packages.text
    assert packages.json()["items"][0]["is_enabled"] is False
    assert configured.status_code == 200, configured.text
    assert configured.json()["items"] == []


@pytest.mark.asyncio
async def test_registration_difference_artifact_previews_as_sheets(tmp_path):
    """xlsx 差异表可在应用内预览；原件下载地址保持不变。"""

    database_path = tmp_path / "product_config.db"
    workbook_path = tmp_path / "registration.xlsx"
    _create_database(database_path)
    _write_registration_workbook(workbook_path)
    migrate_registration_schema(database_path)
    import_domestic_registration_workbook(
        database_path,
        workbook_path,
        source_document_id=1,
    )
    package = _activate_imported_package(database_path, workbook_path)
    client, engine = await _client_for(database_path)

    async with client:
        preview = await client.get(
            f"/api/registrations/package-versions/{package['id']}"
            "/artifacts/difference/sheets"
        )
        download = await client.get(
            f"/api/registrations/package-versions/{package['id']}"
            "/artifacts/difference"
        )
        unknown_type = await client.get(
            f"/api/registrations/package-versions/{package['id']}"
            "/artifacts/unknown/sheets"
        )
        missing = await client.get(
            "/api/registrations/package-versions/999/artifacts/difference/sheets"
        )
    await engine.dispose()

    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["file_name"].endswith(".xlsx")
    assert [sheet["name"] for sheet in body["sheets"]] == ["0729", "Sheet1"]
    matrix, probes = body["sheets"]
    assert matrix["truncated"] is False
    assert ["序号", "型号", "不支持探头", "通道数"] in matrix["rows"]
    assert ["2", "VINNO 10E", "F2-5C", "128"] in matrix["rows"]
    assert probes["rows"][1] == ["F2-5C", "1000530", "1000530"]

    assert download.status_code == 200
    assert unknown_type.status_code == 404
    assert missing.status_code == 404
