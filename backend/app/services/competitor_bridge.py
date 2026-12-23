"""Read-only comparison projection over shared identities and published snapshots."""
from html import escape
from urllib.parse import urlencode

from sqlalchemy import select

from app.models import ProductModel, ProductSeries
from app.models.version import ConfigVersion
from app.services.config_history import build_snapshot_item_comparison_index
from app.services.comparison_documents import _model_key, attach_descriptions
from app.services.knowledge_parameters import (
    ParameterError, ParameterNotFound, SELECTION_LABELS, USABLE_SELECTIONS,
    _snapshot, current_snapshot,
)
from app.services.knowledge_runtime import (
    runtime_for_model, runtime_model_key, runtime_models, runtime_workbook, series_market,
)
from app.services.whitepaper_subseries import get_subseries_editor

# The shared V10 platform groups also contain VINNO 9/8 Private. This pilot
# narrows those memberships to the actual VINNO 10 commercial family.
VINNO_10_NAMES = frozenset({'VINNO 10', 'VINNO 10E', 'VINNO 10P', 'VINNO 10-BRA'})


# Each entry is a verified product identity, with differently named records
# admitted only in the market where that alias applies.
REPRESENTATIVE_MODELS = {
    'ULTIMUS 9E Super': {
        'domestic': ('ULTIMUS 9E Super', 'ULTIMUS 9E Super 科研版(URM)', 'ULTIMUS 9E Super 科研版(非URM)'),
        'overseas': ('ULTIMUS 9', 'ULTIMUS 9(URM)', 'ULTIMUS 9(URM)_BRA'),
    },
    'VINNO 10': {},
    'VINNO 6': {},
    'VINNO 5': {},
}


class BridgeNotFound(ValueError):
    pass


async def battery_comparison(db, name: str) -> dict:
    """Read the latest published configuration per market without creating QA history."""
    name = name.strip()
    model_key = runtime_model_key(name)
    if model_key is None or not (models := await runtime_models(db, model_key)):
        raise BridgeNotFound("未找到明确匹配的便携机型")
    if len({model["market"] for model in models}) != len(models):
        raise ParameterError("同一市场存在多个匹配机型，请核对完整型号")

    measurements, charging, issue = await runtime_workbook(db, model_key)
    issues = [issue] if issue else []
    answers = []
    for model in models:
        try:
            metadata, snapshot = await current_snapshot(db, model["series_id"])
            answer = await runtime_for_model(db, model_key, model, metadata, snapshot, source=(measurements, issue))
        except ParameterError as error:
            issues.append(f"{model['series']} / {model['name']}：{error}")
            continue
        if answer["historical_rows"]:
            answer["scope_note"] += "历史实测与当前配置的对应关系待核实。"
        answers.append(answer)
    return {"model": name, "answers": answers, "charging": charging, "issues": issues}


def comparison_series_name(name: str) -> str:
    return 'VINNO 10' if name in VINNO_10_NAMES else name


def _field(key) -> str:
    return f'{key[0]}:{key[1]}'


async def _members(db, name, *, subseries=False, representative=False):
    catalog = list((await db.scalars(select(ProductModel).where(
        ProductModel.is_enabled.is_(True),
        (ProductModel.status.is_(None) | (ProductModel.status != '已合并')),
    ))).all())
    parents = {row.id: row.name for row in (await db.scalars(select(ProductSeries))).all()}
    name = name.strip()
    unresolved = []
    if representative:
        name = next((key for key in REPRESENTATIVE_MODELS if _model_key(key) == _model_key(name)
                     or key == 'ULTIMUS 9E Super' and _model_key(name) == 'ultimus9'), None)
        if name is None:
            raise BridgeNotFound('未找到该典型机型')
        aliases = REPRESENTATIVE_MODELS[name]
        candidates = [model for model in catalog if _model_key(model.name) in {
            _model_key(alias) for alias in aliases.get(series_market(parents[model.series_id]), (name,))
        }]
    elif subseries:
        try:
            groups = get_subseries_editor(catalog, parents)['groups']
        except (ValueError, OSError) as error:
            raise ParameterError('共享子系列暂不可用，请核对子系列定义') from error
        group = next((entry for entry in groups if entry['name'] == name), None)
        if group is None:
            raise BridgeNotFound('未找到该我方子系列，请重新选择')
        members = set(group['model_ids'])
        candidates = [model for model in catalog if model.id in members]
        unresolved = group['missing_models']
    else:
        name = comparison_series_name(name)
        candidates = [m for m in catalog if comparison_series_name(m.name) == name]
        if not candidates:
            raise BridgeNotFound('未找到该产品身份，不按型号前缀合并其他产品')
    if not representative and not subseries and name == 'VINNO 10':
        try:
            definition = get_subseries_editor(catalog, parents)
        except (ValueError, OSError) as error:
            raise ParameterError('共享产品身份不可用，请核对系列定义') from error
        groups = [g for g in definition['groups'] if g['name'].startswith('V10系-')]
        if any(g['missing_models'] for g in groups):
            raise ParameterError('VINNO 10共享分组有未匹配或不唯一机型，请先核对')
        member_ids = {i for g in groups for i in g['model_ids']}
        candidates = [m for m in candidates if m.id in member_ids]
        if not candidates:
            raise ParameterError('VINNO 10尚无可解析的共享系列成员')
    identities = [(m.series_id, m.name) for m in candidates]
    if len(identities) != len(set(identities)):
        raise ParameterError('同一市场存在重复机型身份，请先核对')
    candidates.sort(key=lambda m: (not parents[m.series_id].endswith('-China'), m.name != name, m.series_id, m.id))
    return name, candidates, parents, unresolved


async def _comparison_snapshots(db, series_id, representative, issues):
    if not representative:
        try:
            return [await current_snapshot(db, series_id)]
        except ParameterNotFound:
            return []
    ids = (await db.scalars(select(ConfigVersion.id).where(ConfigVersion.series_id == series_id)
                            .order_by(ConfigVersion.id.desc()))).all()
    versions = []
    for version_id in ids:
        try:
            versions.append(await _snapshot(db, version_id))
        except (ParameterError, ParameterNotFound) as error:
            issues.append(f'配置快照 {version_id} 未能核验：{error}')
    return versions


async def series_comparison(db, name: str, origin: str, *, subseries: bool = False,
                            representative: bool = False, documents_only: bool = False) -> dict:
    name, members, parents, unresolved = await _members(db, name, subseries=subseries, representative=representative)
    versions: dict = {}
    grouped: dict[str, dict] = {}
    other_selections: dict[str, list[dict]] = {}
    issues: list[str] = []
    included: list[dict] = []
    excluded = [{'model': member, 'reason': '未匹配到唯一的启用机型'} for member in unresolved]
    # Whitepaper callers still need every eligible member and document edition.
    # Only the configuration projection depends on the historical snapshots.
    configuration_members = () if representative and documents_only else members
    for model in configuration_members:
        scope = {'model': model.name, 'series': parents[model.series_id],
                 'market': series_market(parents[model.series_id])}
        if model.series_id not in versions:
            versions[model.series_id] = [
                (metadata, snapshot, {int(item['id']) for item in snapshot['models']},
                 build_snapshot_item_comparison_index(snapshot))
                for metadata, snapshot in await _comparison_snapshots(db, model.series_id, representative, issues)
            ]
        if not versions[model.series_id]:
            issues.append(f'{scope["series"]}没有可读取的配置快照')
            excluded.append({**scope, 'reason': '没有可读取的配置版本'})
            continue
        for metadata, _, model_ids, items in versions[model.series_id]:
            version_scope = {**scope, 'version': metadata['version_number']}
            if model.id not in model_ids:
                if not representative:
                    issues.append(f'{model.name}不在当前发布快照{metadata["id"]}中')
                excluded.append({**version_scope, 'reason': '该版已发布配置表未包含该型号'})
                continue
            has_configuration = False
            for key, item in items.items():
                category = str(item.get('category') or '')
                selection = str(item.get('values', {}).get(str(model.id), {}).get('selection_config') or '').strip()
                if selection not in SELECTION_LABELS:
                    continue
                field = _field(key)
                source_url = f'{origin}/api/competitor-bridge/configuration/{metadata["id"]}?' + urlencode({'model_id': model.id, 'field': field})
                entry = {'modelId': model.id, 'model': model.name, 'seriesId': model.series_id,
                         'market': scope['market'], 'versionId': metadata['id'], 'version': metadata['version_number'],
                         'selection': selection, 'label': SELECTION_LABELS[selection], 'sourceUrl': source_url}
                if selection not in USABLE_SELECTIONS:
                    if subseries or representative:
                        other_selections.setdefault(field, []).append(entry)
                        has_configuration = True
                    continue
                has_configuration = True
                label = str(item.get('zh_desc') or item.get('en_desc') or item.get('ipn') or field)
                row = grouped.setdefault(field, {'field':field, 'label':label, 'value':'', 'selections':[],
                                                 'nameZh': [], 'nameEn': [],
                                                 '_source_names':[], '_category':category})
                for column, key in (('zh_desc', 'nameZh'), ('en_desc', 'nameEn')):
                    name_value = item.get(column)
                    if isinstance(name_value, str) and name_value.strip():
                        name_value = name_value.strip()
                        if name_value not in row[key]:
                            row[key].append(name_value)
                        if name_value not in row['_source_names']:
                            row['_source_names'].append(name_value)
                row['selections'].append(entry)
            if has_configuration:
                included.append(version_scope)
            else:
                excluded.append({**version_scope, 'reason': '该版已发布配置表无可用于对比的配置项'})
    rows = list(grouped.values())
    for row in rows:
        selections = row['selections']
        row['value'] = ' / '.join(dict.fromkeys(s['label'] for s in selections))
        if subseries:
            selections = selections + other_selections.get(row['field'], [])
            values = {entry['label'] for entry in selections}
            if len(values) > 1:
                row['value'] = '随型号而异'
            elif len(selections) < len(included):
                row['value'] += '（部分型号有记录）'
        if representative:
            row['category'] = row['_category']
            selections = selections + other_selections.get(row['field'], [])
            if len({entry['label'] for entry in selections}) > 1:
                row['value'] = '随市场、配置或版次而异'
        row['selection'] = row['value']
        row['sourceVersion'] = ' / '.join(dict.fromkeys(s['version'] for s in selections))
        if not representative:
            row['configuration'] = '；'.join(f"{s['model']}（{s['market'] or '市场待核'}） {s['version']} {s['label']}" for s in selections)
        row['sourceUrl'] = row['configurationSourceUrl'] = selections[0]['sourceUrl']
        row['sourceLabel'] = '；'.join(dict.fromkeys(f"{s['model']} · {s['version']} · {s['label']}" for s in selections))
    snapshots = [(metadata, snapshot) for entries in versions.values() for metadata, snapshot, _, _ in entries]
    documents = await attach_descriptions(db, rows, members, parents, origin, issues,
                                          snapshots=snapshots if representative else None,
                                          marketed_names=REPRESENTATIVE_MODELS.get(name) if representative else None)
    for row in rows:
        if subseries or representative:
            row['selections'].extend(other_selections.get(row['field'], ()))
        row.pop('_source_names')
        row.pop('_category')
    result: dict[str, object] = {'series': name, 'rows': rows, 'aggregation': 'union_of_published_supported_configurations',
              'scopeNote': '系列能力全集；标选配可能因机型不同，不等同于所有机型均标配。说明资料与配置版本分别保留。',
              'models': [{'id': m.id, 'name': m.name, 'seriesId': m.series_id} for m in members],
              'issues': list(dict.fromkeys(issues))}
    if representative:
        result['scopeNote'] = '汇总该典型机型在各市场的已发布配置和可匹配资料。每条证据保留适用市场、配置及版次。'
        result['documentScope'] = documents
        if documents_only:
            result['aggregation'] = 'document_scope'
            result['scopeNote'] = '仅返回该典型机型各市场的资料及版次，未请求配置明细。'
    if subseries or representative:
        result['configurationScope'] = {'included': included, 'excluded': excluded}
    return result


async def configuration_evidence(db, version_id: int, model_id: int, field: str) -> str:
    metadata, snapshot = await _snapshot(db, version_id)
    model = next((m for m in snapshot['models'] if int(m['id']) == model_id), None)
    item = next((v for k,v in build_snapshot_item_comparison_index(snapshot).items() if _field(k) == field), None)
    if model is None or item is None:
        raise BridgeNotFound('该发布快照不存在指定机型或配置项')
    values = item.get('values', {}).get(str(model_id), {})
    label = item.get('zh_desc') or item.get('en_desc') or field
    facts = [('发布版本',metadata['version_number']),('配置范围',metadata['series']),('当前对应机型',model['name']),
             ('IPN',item.get('ipn')),('配置项',label),('英文原文',item.get('en_desc')),
             ('正式选型原值',values.get('selection_config')),
             ('正式选型',SELECTION_LABELS.get(values.get('selection_config'), '正式选型未明确'))]
    table = ''.join(f'<tr><th>{escape(k)}</th><td>{escape(str(v or "—"))}</td></tr>' for k,v in facts)
    return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>已发布配置原文</title><style>body{font:15px system-ui;margin:32px;max-width:900px}th,td{padding:8px 12px;border:1px solid #ddd;text-align:left}table{border-collapse:collapse}p{color:#666}</style><h1>已发布配置原文</h1><p>配置内容读取指定冻结快照，未使用研发当前配置；机型按现有身份映射显示。</p><table>'+table+'</table></html>'
