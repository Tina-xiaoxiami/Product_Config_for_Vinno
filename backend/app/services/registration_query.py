"""注册红线与选型配置的分层查询。"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.registration_rules import evaluate_probe_availability, normalize_business_name


async def list_configured_registration_models(
    session: AsyncSession,
    *,
    country_code: str,
    include_disabled: bool = False,
) -> list[dict]:
    result = await session.execute(
        text(
            """
            SELECT product.id AS product_model_id,
                   product.name AS product_model_name,
                   version_model.id AS registration_model_id,
                   version_model.model_name AS registration_model_name,
                   link.mapping_type,
                   version_model.channel_count,
                   package.id AS registration_package_id,
                   package.registration_number,
                   package.display_name AS registration_package_name
            FROM product_registration_model_links link
            JOIN product_models product ON product.id = link.product_model_id
            JOIN registration_packages package
              ON package.id = link.registration_package_id
            JOIN registration_package_versions package_version
              ON package_version.package_id = package.id
             AND package_version.status = 'active'
            JOIN registration_package_version_models version_model
              ON version_model.version_id = package_version.id
             AND version_model.registration_model_id = link.registration_model_id
            WHERE package.country_code = :country_code
              AND link.review_status = 'approved'
              AND (:include_disabled = 1 OR package.is_enabled = 1)
            ORDER BY product.id
            """
        ),
        {
            "country_code": country_code,
            "include_disabled": int(include_disabled),
        },
    )
    return [dict(row._mapping) for row in result]


async def list_registration_models(
    session: AsyncSession,
    *,
    country_code: str,
    query: str | None,
    skip: int,
    limit: int,
) -> tuple[list[dict], int]:
    cleaned_query = str(query or "").strip()
    params = {
        "country_code": country_code,
        "search_pattern": f"%{cleaned_query}%" if cleaned_query else None,
        "skip": skip,
        "limit": limit,
    }
    filters = """
        package.country_code = :country_code
        AND package_version.status = 'active'
        AND (
            :search_pattern IS NULL
            OR version_model.model_name LIKE :search_pattern
        )
    """
    total_result = await session.execute(
        text(
            f"""
            SELECT COUNT(*)
            FROM registration_package_version_models version_model
            JOIN registration_package_versions package_version
              ON package_version.id = version_model.version_id
            JOIN registration_packages package ON package.id = package_version.package_id
            WHERE {filters}
            """
        ),
        params,
    )
    result = await session.execute(
        text(
            f"""
            SELECT version_model.id,
                   package.country_code,
                   version_model.model_name,
                   version_model.channel_count,
                   package_version.difference_document_id AS source_document_id
            FROM registration_package_version_models version_model
            JOIN registration_package_versions package_version
              ON package_version.id = version_model.version_id
            JOIN registration_packages package ON package.id = package_version.package_id
            WHERE {filters}
            ORDER BY package.id, version_model.id
            LIMIT :limit OFFSET :skip
            """
        ),
        params,
    )
    return [dict(row._mapping) for row in result], int(total_result.scalar_one())


async def list_registration_model_catalog(
    session: AsyncSession,
    *,
    country_code: str,
    query: str | None,
    skip: int,
    limit: int,
) -> tuple[list[dict], int]:
    search = normalize_business_name(query).casefold()
    result = await session.execute(
        text(
            """
            WITH package_models AS (
                SELECT member_version.package_id, member.normalized_name AS model_key,
                       MIN(member.model_name) AS model_name
                FROM registration_package_version_models member
                JOIN registration_package_versions member_version ON member_version.id = member.version_id
                JOIN registration_packages member_package ON member_package.id = member_version.package_id
                WHERE member_package.country_code = :country_code
                  AND member_version.status IN ('active', 'superseded')
                  AND (:search = '' OR instr(member.normalized_name, :search) > 0)
                GROUP BY member_version.package_id, member.normalized_name
            )
            SELECT version_model.id AS registration_model_id, package_models.model_key,
                   COALESCE(version_model.model_name, package_models.model_name) AS model_name,
                   version_model.channel_count,
                   package.id AS package_id, package.registration_number,
                   package.display_name AS package_name, package.is_enabled,
                   version.id AS version_id, version.version_no, version.status,
                   version.effective_date, version.published_at,
                   version.difference_document_id AS source_document_id
            FROM package_models
            JOIN registration_package_versions version ON version.package_id = package_models.package_id
            JOIN registration_packages package ON package.id = version.package_id
            LEFT JOIN registration_package_version_models version_model
              ON version_model.version_id = version.id AND version_model.normalized_name = package_models.model_key
            WHERE version.status IN ('active', 'superseded')
            ORDER BY CASE
                       WHEN version.status = 'active' AND package.is_enabled = 1
                            AND version_model.id IS NOT NULL THEN 0
                       WHEN version.status = 'active' AND package.is_enabled = 1 THEN 1
                       WHEN version.status = 'active' THEN 2
                       ELSE 3
                     END,
                     COALESCE(date(version.effective_date), date(version.published_at)) DESC,
                     version.published_at DESC, version.id DESC, version_model.id, package_models.model_key
            """
        ),
        {"country_code": country_code, "search": search},
    )
    models: dict[str, dict] = {}
    for row in result.mappings():
        scope = dict(row)
        key = scope.pop("model_key")
        name = scope.pop("model_name")
        if key not in models:
            models[key] = {"model_key": key, "model_name": name, "scopes": []}
        models[key]["scopes"].append(scope)
    return list(models.values())[skip : skip + limit], len(models)


async def list_registration_model_probes(
    session: AsyncSession,
    *,
    registration_model_id: int,
    include_history: bool = False,
) -> dict | None:
    params = {
        "registration_model_id": registration_model_id,
        "include_history": int(include_history),
    }
    model_result = await session.execute(
        text(
            """
            SELECT version_model.id,
                   package.country_code,
                   version_model.model_name,
                   package_version.difference_document_id AS source_document_id
            FROM registration_package_version_models version_model
            JOIN registration_package_versions package_version
              ON package_version.id = version_model.version_id
             AND (package_version.status = 'active'
                  OR (:include_history = 1 AND package_version.status = 'superseded'))
            JOIN registration_packages package ON package.id = package_version.package_id
            WHERE version_model.id = :registration_model_id
            """
        ),
        params,
    )
    model = model_result.one_or_none()
    if model is None:
        return None

    result = await session.execute(
        text(
            """
            SELECT matrix.id AS matrix_id,
                   probe.registration_probe_id AS probe_id,
                   probe.probe_model,
                   probe.ipn,
                   matrix.registration_status,
                   item.id AS config_item_id,
                   item.zh_desc AS config_name,
                   probe_master.id AS probe_master_id,
                   probe_master.model_number AS probe_master_model,
                   package_version.difference_document_id AS source_document_id,
                   matrix.source_ref
            FROM registration_package_version_model_probes matrix
            JOIN registration_package_version_probes probe
              ON probe.id = matrix.version_probe_id
            JOIN registration_package_versions package_version
              ON package_version.id = matrix.version_id
             AND (package_version.status = 'active'
                  OR (:include_history = 1 AND package_version.status = 'superseded'))
            LEFT JOIN config_items item
              ON probe.ipn IS NOT NULL
             AND item.ipn = probe.ipn AND item.category = 'Probes'
            LEFT JOIN probe_model_variants variant
              ON variant.id = (
                  SELECT MIN(candidate.id)
                  FROM probe_model_variants candidate
                  WHERE probe.ipn IS NOT NULL
                    AND candidate.ipn IS NOT NULL
                    AND UPPER(TRIM(candidate.ipn)) = UPPER(TRIM(probe.ipn))
              )
            LEFT JOIN probe_models probe_master
              ON probe_master.id = variant.probe_model_id
            WHERE matrix.version_model_id = :registration_model_id
            ORDER BY probe.id
            """
        ),
        params,
    )
    items = [dict(row._mapping) for row in result]
    return {
        "registration_model_id": int(model.id),
        "country_code": model.country_code,
        "model_name": model.model_name,
        "source_document_id": (
            int(model.source_document_id) if model.source_document_id else None
        ),
        "items": items,
        "total": len(items),
    }


def _probe_summary(items: list[dict]) -> dict[str, int]:
    return {
        "registered": sum(item["registration_status"] == "registered" for item in items),
        "unregistered": sum(item["registration_status"] == "unregistered" for item in items),
        "standard": sum(item["effective_status"] == "X" for item in items),
        "optional": sum(item["effective_status"] == "O" for item in items),
        "tender": sum(item["effective_status"] == "Δ" for item in items),
        "undefined": sum(item["effective_status"] == "未定义" for item in items),
        "auxiliary": sum(bool(item["current_config_note"]) for item in items),
        "conflicts": sum(bool(item["conflict"]) for item in items),
    }


async def list_product_registration_probes(
    session: AsyncSession,
    *,
    product_model_id: int,
    query: str | None,
    registration_status: str | None,
    effective_status: str | None,
    skip: int,
    limit: int,
    registration_package_id: int | None = None,
) -> dict | None:
    params = {
        "product_model_id": product_model_id,
        "registration_package_id": registration_package_id,
    }
    mapping_result = await session.execute(
        text(
            """
            SELECT product.id AS product_model_id,
                   product.name AS product_model_name,
                   version_model.id AS registration_model_id,
                   version_model.model_name AS registration_model_name,
                   package_version.difference_document_id AS source_document_id,
                   link.mapping_type,
                   package.id AS registration_package_id,
                   package.registration_number,
                   package.display_name AS registration_package_name,
                   package_version.id AS registration_package_version_id
            FROM product_registration_model_links link
            JOIN product_models product ON product.id = link.product_model_id
            JOIN registration_packages package
              ON package.id = link.registration_package_id
            JOIN registration_package_versions package_version
              ON package_version.package_id = package.id
             AND package_version.status = 'active'
            JOIN registration_package_version_models version_model
              ON version_model.version_id = package_version.id
             AND version_model.registration_model_id = link.registration_model_id
            WHERE product.id = :product_model_id
              AND link.review_status = 'approved'
              AND package.is_enabled = 1
              AND (
                  :registration_package_id IS NULL
                  OR package.id = :registration_package_id
              )
            ORDER BY package.id
            """
        ),
        params,
    )
    mappings = mapping_result.all()
    if not mappings:
        return None

    # 结论按「探头型号 → 该型号在探头基础数据里的全部变体 IPN → 配置管理选型类别」算：
    # 只要有一个变体在本机型的选型类别是正式类别（X/O/Δ），该探头就判为支持，并取该类别。
    # 注册资料里的 IPN 不参与判定 —— 注册证只有"探头型号"的概念，且 national 的
    # registration_probes 是全国共用的一行，会被别的证（含已停用的证）改写。
    result = await session.execute(
        text(
            """
            SELECT package.id AS registration_package_id,
                   country_probe.id AS probe_id,
                   country_probe.probe_model,
                   COALESCE(item.ipn, probe.ipn, country_probe.ipn) AS ipn,
                   COALESCE(matrix.registration_status, 'unregistered')
                       AS registration_status,
                   value.selection_config, value.current_config,
                   item.id AS config_item_id, item.zh_desc AS config_name,
                   probe_master.id AS probe_master_id,
                   probe_master.model_number AS probe_master_model,
                   package_version.difference_document_id AS source_document_id
            FROM product_registration_model_links link
            JOIN registration_packages package
              ON package.id = link.registration_package_id
            JOIN registration_package_versions package_version
              ON package_version.package_id = package.id
             AND package_version.status = 'active'
            JOIN registration_package_version_models version_model
              ON version_model.version_id = package_version.id
             AND version_model.registration_model_id = link.registration_model_id
            JOIN registration_probes country_probe
              ON country_probe.country_code = package.country_code
             AND country_probe.source_status = 'active'
            LEFT JOIN registration_package_version_probes probe
              ON probe.version_id = package_version.id
             AND probe.normalized_model = country_probe.normalized_model
            LEFT JOIN registration_package_version_model_probes matrix
              ON matrix.version_model_id = version_model.id
             AND matrix.version_id = package_version.id
             AND matrix.version_probe_id = probe.id
            LEFT JOIN config_items item
              ON item.id = (
                  -- 候选 IPN 按「配置管理的**英文描述** = 证上的探头型号」找。
                  -- 不能拿探头管理的型号字段当匹配键：那里不一定建过该型号
                  -- （例如 F4-9E 在探头管理里没有，配置管理里有 3 行英文描述是 F4-9E）。
                  -- 英文描述带括号补充时也认（例如 X4-9E(Straight handle)）。
                  SELECT candidate_item.id
                  FROM config_items candidate_item
                  LEFT JOIN config_values candidate_value
                    ON candidate_value.item_id = candidate_item.id
                   AND candidate_value.model_id = :product_model_id
                  WHERE candidate_item.category = 'Probes'
                    AND (
                        UPPER(TRIM(COALESCE(candidate_item.en_desc, '')))
                          = UPPER(TRIM(country_probe.probe_model))
                        OR instr(
                             UPPER(TRIM(COALESCE(candidate_item.en_desc, ''))),
                             UPPER(TRIM(country_probe.probe_model)) || '('
                           ) = 1
                        OR instr(
                             UPPER(TRIM(COALESCE(candidate_item.en_desc, ''))),
                             UPPER(TRIM(country_probe.probe_model)) || '（'
                           ) = 1
                    )
                  ORDER BY
                    -- 只要有候选在本机型是正式类别（X/O/Δ）就算支持，并取该类别；
                    -- 都没有时回退到任意候选，保证配置项名称与"研发当前配置"
                    -- 备注照旧能取到（备注只作提示，不参与判定）。
                    CASE WHEN UPPER(REPLACE(TRIM(COALESCE(candidate_value.selection_config, '')),
                                            '∆', 'Δ')) IN ('X', 'O', 'Δ')
                         THEN 0 ELSE 1 END,
                    CASE WHEN candidate_value.id IS NULL THEN 1 ELSE 0 END,
                    candidate_item.id
                  LIMIT 1
              )
            LEFT JOIN probe_models probe_master
              ON UPPER(TRIM(probe_master.model_number))
               = UPPER(TRIM(country_probe.probe_model))
            LEFT JOIN config_values value
              ON value.item_id = item.id
             AND value.model_id = :product_model_id
            WHERE link.product_model_id = :product_model_id
              AND link.review_status = 'approved'
              AND package.is_enabled = 1
              AND (
                  :registration_package_id IS NULL
                  OR package.id = :registration_package_id
              )
            ORDER BY package.id, country_probe.id
            """
        ),
        params,
    )

    cleaned_query = str(query or "").strip().casefold()
    items_by_package: dict[int, list[dict]] = {
        int(mapping.registration_package_id): [] for mapping in mappings
    }
    for row in result:
        policy = evaluate_probe_availability(
            registered=row.registration_status == "registered",
            selection_config=row.selection_config,
            current_config=row.current_config,
        )
        item = {
            "probe_id": int(row.probe_id),
            "probe_model": row.probe_model,
            "ipn": row.ipn,
            "registration_status": row.registration_status,
            "registration_symbol": (
                "#" if row.registration_status == "unregistered" else "已注册"
            ),
            "selection_config": row.selection_config,
            "current_config": row.current_config,
            "effective_status": policy.effective_status,
            "status_source": policy.status_source,
            "strategy_is_formal": policy.is_formal,
            "current_config_note": policy.current_config_note,
            "conflict": policy.conflict,
            "config_item_id": int(row.config_item_id) if row.config_item_id else None,
            "config_name": row.config_name,
            "probe_master_id": (
                int(row.probe_master_id) if row.probe_master_id else None
            ),
            "probe_master_model": row.probe_master_model,
            "source_document_id": (
                int(row.source_document_id) if row.source_document_id else None
            ),
        }
        searchable = " ".join(
            str(value or "")
            for value in (item["probe_model"], item["ipn"], item["config_name"])
        ).casefold()
        if cleaned_query and cleaned_query not in searchable:
            continue
        if registration_status and item["registration_status"] != registration_status:
            continue
        if effective_status and item["effective_status"] != effective_status:
            continue
        items_by_package[int(row.registration_package_id)].append(item)

    registrations: list[dict] = []
    for mapping in mappings:
        items = items_by_package[int(mapping.registration_package_id)]
        registrations.append(
            {
                "registration_model_id": int(mapping.registration_model_id),
                "registration_model_name": mapping.registration_model_name,
                "source_document_id": (
                    int(mapping.source_document_id)
                    if mapping.source_document_id
                    else None
                ),
                "mapping_type": mapping.mapping_type,
                "registration_package_id": int(mapping.registration_package_id),
                "registration_number": mapping.registration_number,
                "registration_package_name": mapping.registration_package_name,
                "items": items[skip : skip + limit],
                "total": len(items),
                "skip": skip,
                "limit": limit,
                "summary": _probe_summary(items),
            }
        )

    return {
        "product_model_id": int(mappings[0].product_model_id),
        "product_model_name": mappings[0].product_model_name,
        "registrations": registrations,
        "total_registrations": len(registrations),
    }
