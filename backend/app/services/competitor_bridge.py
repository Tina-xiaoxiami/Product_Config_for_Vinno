"""Read-only comparison projection over shared identities and published snapshots."""
from html import escape
import re
from urllib.parse import urlencode

from sqlalchemy import bindparam, select, text

from app.models import ProductModel, ProductSeries
from app.services.config_history import build_snapshot_item_comparison_index
from app.services.knowledge_feature_detail import _mentions_feature
from app.services.knowledge_parameters import (
    ParameterError, ParameterNotFound, SELECTION_LABELS, USABLE_SELECTIONS,
    _snapshot, current_snapshot,
)
from app.services.knowledge_sources import CitationSourceError, citation_evidence
from app.services.knowledge_runtime import series_market
from app.services.whitepaper_subseries import get_subseries_editor

# The shared V10 platform groups also contain VINNO 9/8 Private. This pilot
# narrows those memberships to the actual VINNO 10 commercial family.
VINNO_10_NAMES = frozenset({'VINNO 10', 'VINNO 10E', 'VINNO 10P', 'VINNO 10-BRA'})


class BridgeNotFound(ValueError):
    pass


def comparison_series_name(name: str) -> str:
    return 'VINNO 10' if name in VINNO_10_NAMES else name


def _field(key) -> str:
    return f'{key[0]}:{key[1]}'


_SECTION_HEADING = re.compile(r'^\d{1,2}(?:(?:\.\d{1,3})+\.?\s*|[.、]\s+)(?=[A-Za-z\u3400-\u9fff])')
_BULLET = re.compile(r'^[•●▪\uf06c]\s*')


def _reflow(lines: list[str]) -> str:
    text = '\n'.join(lines)
    text = re.sub(r'(?<=[\u3400-\u9fff])\n|\n(?=[\u3400-\u9fff])', '', text)
    return ' '.join(text.split())


def _whitepaper_excerpt(text: str, names: list[str]) -> dict[str, str]:
    """Read only the body under one identifiable numbered heading on the cited page."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    boundaries = [index for index, line in enumerate(lines) if _SECTION_HEADING.match(line)]
    matches = []
    for start, end in zip(boundaries, [*boundaries[1:], len(lines)]):
        block = lines[start:end]
        bullets = [index for index, line in enumerate(block) if _BULLET.match(line)]
        if not bullets:
            continue
        heading = _reflow(block[:bullets[0]])
        if not _mentions_feature(heading, names):
            continue
        body = '\n'.join(_reflow([_BULLET.sub('', block[first]), *block[first+1:last]])
                         for first, last in zip(bullets, [*bullets[1:], len(block)]))
        if body:
            matches.append({'section': heading, 'excerpt': body if len(body) <= 650 else body[:649] + '…'})
    return matches[0] if len(matches) == 1 else {}


async def _members(db, name):
    catalog = list((await db.scalars(select(ProductModel).where(
        ProductModel.is_enabled.is_(True),
        (ProductModel.status.is_(None) | (ProductModel.status != '已合并')),
    ))).all())
    parents = {row.id: row.name for row in (await db.scalars(select(ProductSeries))).all()}
    name = comparison_series_name(name.strip())
    candidates = [m for m in catalog if comparison_series_name(m.name) == name]
    if not candidates:
        raise BridgeNotFound('未找到该产品身份，不按型号前缀合并其他产品')
    if name == 'VINNO 10':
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
    return name, candidates, parents


async def _document_references(db, rows, members, origin, issues):
    # Descriptive source references are separate from the current configuration.
    # A historical manual is never promoted to the current configuration version.
    names = {m.name for m in members}
    chunks = (await db.execute(text('''SELECT d.id AS document_id,d.title,d.product_series,d.document_type,
        d.version,d.sha256,c.id AS chunk_id,c.content,c.section_name
        FROM knowledge_documents d JOIN knowledge_document_extractions e ON e.document_id=d.id
        JOIN knowledge_document_chunks c ON c.document_id=d.id
        WHERE d.source_status='active' AND e.status='completed' AND e.source_sha256=d.sha256
          AND d.product_series IN :names AND LOWER(d.file_name) LIKE '%.pdf'
        ORDER BY CASE d.market WHEN 'domestic' THEN 0 ELSE 1 END,d.id DESC,c.chunk_index LIMIT 1000''')
        .bindparams(bindparam('names', expanding=True)), {'names':sorted(names)})).mappings().all()
    if len(chunks) == 1000:
        issues.append('说明资料片段达到1000条上限，未命中项仍保留冻结配置出处')
    checked = {}
    for row in rows:
        terms = [name for name in row['_source_names'] if len(name.strip()) >= 4]
        if not terms:
            continue
        for chunk in chunks:
            if not _mentions_feature((chunk['section_name'] or '') + '\n' + chunk['content'], terms):
                continue
            may_have_excerpt = (row['_is_feature'] and chunk['document_type'] == 'whitepaper'
                                and bool(_whitepaper_excerpt(chunk['content'], terms)))
            if 'documentEvidence' in row and not may_have_excerpt:
                continue
            key = (chunk['document_id'], chunk['chunk_id'])
            if key not in checked:
                if len(checked) >= 24:
                    issues.append('本次原文核验达到24个片段上限，其余项保留冻结配置出处')
                    break
                try:
                    checked[key] = await citation_evidence(db, chunk['document_id'], chunk['sha256'], chunk_id=chunk['chunk_id'])
                except CitationSourceError as error:
                    checked[key] = None
                    issues.append(f"资料{chunk['document_id']}原件核验未通过：{error}")
            evidence = checked[key]
            if evidence is None:
                continue
            excerpt = _whitepaper_excerpt(evidence['text'], terms) if may_have_excerpt else {}
            if not excerpt and 'documentEvidence' in row:
                continue
            evidence_url = f"{origin}/api/knowledge/documents/{chunk['document_id']}/evidence?" + urlencode({'version_id':chunk['sha256'], 'chunk_id':chunk['chunk_id']})
            row['sourceUrl'] = origin + evidence['preview_url'] if evidence.get('page') else evidence_url
            row['sourceVersion'] = chunk['version']
            row['sourceLabel'] = f"{chunk['title']} · {evidence['source_ref']}（说明资料{chunk['version']}；配置版本见各机型）"
            row['documentEvidence'] = {'url':evidence_url, 'documentVersion':chunk['version'],
                                       'model':chunk['product_series'], 'sourceRef':evidence['source_ref'],
                                       'page':evidence['page'], **excerpt}
            if excerpt:
                break


async def series_comparison(db, name: str, origin: str) -> dict:
    name, members, parents = await _members(db, name)
    versions: dict = {}
    grouped: dict[str, dict] = {}
    issues: list[str] = []
    for model in members:
        if model.series_id not in versions:
            try:
                versions[model.series_id] = await current_snapshot(db, model.series_id)
            except ParameterNotFound:
                versions[model.series_id] = None
                issues.append(f'{parents[model.series_id]}没有已发布配置快照')
        if versions[model.series_id] is None:
            continue
        metadata, snapshot = versions[model.series_id]
        if model.id not in {int(m['id']) for m in snapshot['models']}:
            issues.append(f'{model.name}不在当前发布快照{metadata["id"]}中')
            continue
        for key, item in build_snapshot_item_comparison_index(snapshot).items():
            selection = str(item.get('values', {}).get(str(model.id), {}).get('selection_config') or '').strip()
            if selection not in USABLE_SELECTIONS:
                continue
            field = _field(key)
            label = str(item.get('zh_desc') or item.get('en_desc') or item.get('ipn') or field)
            is_feature = str(item.get('category') or '').strip().casefold() == 'optional features'
            row = grouped.setdefault(field, {'field':field, 'label':label, 'value':'', 'selections':[],
                                             '_source_names':[], '_is_feature':is_feature})
            row['_is_feature'] = row['_is_feature'] and is_feature
            for original_name in (item.get('zh_desc'), item.get('en_desc')):
                if original_name and original_name not in row['_source_names']:
                    row['_source_names'].append(original_name)
            source_url = f'{origin}/api/competitor-bridge/configuration/{metadata["id"]}?' + urlencode({'model_id':model.id, 'field':field})
            row['selections'].append({'modelId':model.id, 'model':model.name, 'seriesId':model.series_id,
                'market':series_market(parents[model.series_id]),
                'versionId':metadata['id'], 'version':metadata['version_number'],
                'selection':selection, 'label':SELECTION_LABELS[selection], 'sourceUrl':source_url})
    rows = list(grouped.values())
    for row in rows:
        selections = row['selections']
        row['value'] = ' / '.join(dict.fromkeys(s['label'] for s in selections))
        row['selection'] = row['value']
        row['sourceVersion'] = ' / '.join(dict.fromkeys(s['version'] for s in selections))
        row['configuration'] = '；'.join(f"{s['model']}（{s['market'] or '市场待核'}） {s['version']} {s['label']}" for s in selections)
        row['sourceUrl'] = row['configurationSourceUrl'] = selections[0]['sourceUrl']
        row['sourceLabel'] = '；'.join(dict.fromkeys(f"{s['model']} · {s['version']} · {s['label']}" for s in selections))
    await _document_references(db, rows, members, origin, issues)
    for row in rows:
        row.pop('_source_names')
        row.pop('_is_feature')
    return {'series':name, 'rows':rows, 'aggregation':'union_of_published_supported_configurations',
            'scopeNote':'系列能力全集；标选配可能因机型不同，不等同于所有机型均标配。说明资料与配置版本分别保留。',
            'models':[{'id':m.id, 'name':m.name, 'seriesId':m.series_id} for m in members],
            'issues':list(dict.fromkeys(issues))}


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
