"""One calculation path for probe drafts, previews, publication and exports."""
from copy import deepcopy
import hashlib
import json
import re
import unicodedata

from fastapi import HTTPException
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from app.models import ConfigItem, ConfigValue, ConfigVersion, ProductModel, ProductSeries
from app.models.probe import ProbeModel, ProbeModelVariant, Feature, ProductProbeConfig, Application, CategoryApplication, ProbeCategory, FeatureGroup, TemplateFeature, TemplateVersion
from app.models.probe_workspace import ProbeWorkspace, ProbeWorkspaceMember
from app.services.model_identity import active_model_filter
from app.services.probe_materials import extend_material_catalog
from app.services.whitepaper_subseries import get_subseries_editor, SubseriesSourceError
from app.services.config_history import build_series_snapshot
from app.services.config_publication import resolve_version_number, ensure_no_pending_drafts
from app.services.registration_rules import normalize_business_name


STATUSES = {'supported', 'conditional', 'unsupported', 'pending'}
RULE_FIELDS = {'defined_status', 'current_status', 'defined_excludes', 'current_excludes', 'notes'}
RULE_FIELDS.add('priority')
RULE_FIELDS.update({'defined_tender', 'current_tender', 'defined_includes', 'current_includes'})
PRIORITIES = {None, '标1', '标2', '标3', '新', '新(未优化)', '新(未发放)'}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def signature(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def row_key(row):
    return f"{row['probe_model_id']}:{row.get('variant_id') or 0}:{row['feature_id']}"


def scope_member_ids(scope):
    """Disabled members retain ownership and sparse rules until explicitly removed."""
    return set(scope['model_ids']) | set(scope.get('excluded_model_ids', []))


async def shared_scope(db, groups, combinations):
    models = list((await db.scalars(select(ProductModel).where(active_model_filter(include_disabled=True)).order_by(ProductModel.id))).all())
    enabled_ids = {model.id for model in models if model.is_enabled}
    parents = {r.id: r.name for r in (await db.execute(select(ProductSeries.id, ProductSeries.name))).all()}
    try:
        shared = get_subseries_editor(models, parents)
    except SubseriesSourceError as error:
        raise HTTPException(503, str(error)) from error
    selected = []
    for names, field in ((groups, 'groups'), (combinations, 'combinations')):
        lookup = {g['name']: g for g in shared[field]}
        for name in dict.fromkeys(names):
            if name not in lookup:
                raise HTTPException(409, f'子系列或组合 {name} 已变化，请刷新')
            group = lookup[name]
            if group.get('missing_models') or group.get('unresolved_refs'):
                raise HTTPException(422, f'{name} 存在未匹配机型，请先核对子系列')
            selected.extend(group['model_ids'])
    if not selected:
        raise HTTPException(422, '请至少选择一个有效子系列或组合')
    effective_ids = set(selected).intersection(enabled_ids)
    if not effective_ids:
        raise HTTPException(422, '所选子系列或组合没有启用的机型')
    return {'groups': sorted(set(groups)), 'combinations': sorted(set(combinations)),
            'revision': shared['revision'], 'model_ids': sorted(effective_ids),
            'excluded_model_ids': sorted(set(selected) - enabled_ids)}


async def catalog(db):
    from app.services.feature_catalog import probe_matrix_scope
    from app.services.template_feature_catalog import read_template_snapshot
    probes = list((await db.scalars(select(ProbeModel).order_by(ProbeModel.id))).all())
    variants = list((await db.scalars(select(ProbeModelVariant).order_by(ProbeModelVariant.id))).all())
    features = list((await db.scalars(select(Feature).where(probe_matrix_scope()).order_by(Feature.sort_order, Feature.id))).all())
    links = (await db.execute(select(CategoryApplication.category_id, Application.name).join(Application))).all()
    typed_links = (await db.execute(select(CategoryApplication.category_id, CategoryApplication.probe_type, Application.name).join(Application).order_by(Application.sort_order, Application.id))).all()
    templates = list((await db.scalars(select(TemplateFeature).order_by(TemplateFeature.category_id, TemplateFeature.feature_id))).all())
    template_rows = [{'category_id': t.category_id, 'feature_id': t.feature_id, 'default_support': t.default_support, 'default_excludes': t.default_excludes} for t in templates]
    version = None
    for candidate in (await db.scalars(select(TemplateVersion).order_by(TemplateVersion.id.desc()))).all():
        try:
            saved_templates, members = read_template_snapshot(candidate.snapshot_data)
            live_members = [{'feature_id': feature.id, 'group_id': feature.group_id} for feature in sorted(features, key=lambda feature: feature.id)]
            membership_matches = members is None or sorted(members, key=lambda member: member['feature_id']) == live_members
            if membership_matches and sorted(saved_templates, key=lambda t: (t['category_id'], t['feature_id'])) == template_rows:
                version = candidate
                break
        except (ValueError, TypeError, KeyError):
            continue
    result = {
        'probes': [{'id': p.id, 'name': p.model_number, 'category_id': p.category_id} for p in probes],
        'variants': [{'id': v.id, 'probe_model_id': v.probe_model_id, 'ipn': v.ipn, 'internal_model': v.internal_model, 'notes': v.notes} for v in variants],
        'features': [{'id': f.id, 'name': f.name, 'ipn': f.ipn, 'config_item_id': f.config_item_id, 'group_id': f.group_id, 'sort_order': f.sort_order} for f in features],
        'categories': [{'id': c.id, 'name': c.name, 'sort_order': c.sort_order} for c in (await db.scalars(select(ProbeCategory).order_by(ProbeCategory.sort_order, ProbeCategory.id))).all()],
        'feature_groups': [{'id': g.id, 'name': g.name} for g in (await db.scalars(select(FeatureGroup).where(FeatureGroup.id.in_({f.group_id for f in features})).order_by(FeatureGroup.sort_order, FeatureGroup.id))).all()],
        'category_apps': {str(p.category_id): {kind: [r.name for r in typed_links if r.category_id == p.category_id and r.probe_type == kind] for kind in ('regular', 'poc')} for p in probes},
        'templates': template_rows,
        'template_version': {'id': version.id, 'number': version.version_number} if version else None,
        'applications': {str(p.category_id): sorted({r.name for r in links if r.category_id == p.category_id}) for p in probes},
    }
    items = (await db.scalars(select(ConfigItem).where(ConfigItem.category == 'Probes').order_by(ConfigItem.row_index, ConfigItem.id))).all()
    return extend_material_catalog(result, [dict(id=i.id, ipn=i.ipn, rd_name=i.rd_name, en_desc=i.en_desc) for i in items])


async def material_sync_plan(db, document, cat=None):
    cat = cat if cat is not None else await catalog(db)
    values = (await db.scalars(select(ConfigValue).join(ConfigItem, ConfigValue.item_id == ConfigItem.id).where(
        ConfigItem.category == 'Probes', ConfigValue.model_id.in_(document['scope']['model_ids'])
    ).order_by(ConfigValue.item_id, ConfigValue.model_id))).all()
    supported = {value.item_id for value in values if any(config_gate(getattr(value, field)) == 'supported' for field in ('current_config', 'final_config'))}
    identities = {(r['probe_model_id'], r.get('variant_id')) for r in document['rows']}
    variants = {v['id']: v for v in cat['variants']}
    missing, unmapped, seen = [], [], set()
    for material in cat['config_materials']:
        if material['config_item_id'] not in supported:
            continue
        target = (material['probe_model_id'], material['variant_id'])
        if target in seen:
            continue
        seen.add(target)
        if material['category_pending']:
            unmapped.append(material)
        source_identity = (-material['config_item_id'], -material['config_item_id'])
        exists = source_identity in identities or target in identities or any(
            pid == material['probe_model_id'] and material['ipn'] and variants.get(vid, {}).get('ipn') == material['ipn']
            for pid, vid in identities)
        if not exists:
            missing.append(material)
    return {'source_count': len(seen), 'missing_count': len(missing), 'missing_materials': missing,
            'unmapped_count': len(unmapped), 'unmapped_materials': unmapped}


async def sync_config_materials(db, document, cat=None):
    cat = cat if cat is not None else await catalog(db)
    plan = await material_sync_plan(db, document, cat)
    document = deepcopy(document)
    if not cat['features'] and plan['missing_count']:
        raise HTTPException(422, '请先维护功能模板，再补齐探头物料')
    # Add identities only. Template resolution expands all function columns, while
    # old current values, notes and sparse model rules remain untouched.
    for material in plan['missing_materials']:
        document['rows'].append({'probe_model_id': material['probe_model_id'], 'variant_id': material['variant_id'],
                                 'feature_id': cat['features'][0]['id'], 'current_status': 'pending',
                                 'current_excludes': [], 'notes': '', 'priority': None})
    return resolve_template_definitions(document, cat)


async def validate_document(db, document, *, refresh=False):
    document = deepcopy(document)
    try:
        old_scope = document['scope']
        actual = await shared_scope(db, old_scope['groups'], old_scope['combinations'])
        if not refresh and old_scope != actual:
            raise HTTPException(409, '子系列成员或共享定义已变化，请更新范围并重新核对草稿')
        document['scope'] = actual
        cat = await catalog(db)
        probe_ids = {p['id'] for p in cat['probes']}
        feature_ids = {f['id'] for f in cat['features']}
        variants = {v['id']: v for v in cat['variants']}
        rows = document['rows']
        if not isinstance(rows, list) or len(rows) > 20000:
            raise ValueError('总集条目格式或数量无效')
        keys = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) - RULE_FIELDS - {'probe_model_id', 'variant_id', 'feature_id'}:
                raise ValueError('总集包含未知字段')
            if row['probe_model_id'] not in probe_ids or row['feature_id'] not in feature_ids:
                raise ValueError('总集包含未知探头或功能编号')
            variant = row.get('variant_id')
            if variant and (variant not in variants or variants[variant]['probe_model_id'] != row['probe_model_id']):
                raise ValueError('探头变体不属于该探头')
            if not variant and any(v['probe_model_id'] == row['probe_model_id'] for v in cat['variants']):
                raise ValueError('该探头有物料变体，请选择明确的探头/IPN')
            key = row_key(row)
            if key in keys:
                raise ValueError('总集包含重复的探头变体与功能')
            keys.add(key)
            validate_rule(row)
            row.setdefault('variant_id', None)
            row.setdefault('priority', None)
            row.setdefault('notes', '')
            for side in ('defined', 'current'):
                row.setdefault(side + '_status', 'pending')
                row.setdefault(side + '_excludes', [])
                row[side + '_excludes'] = sorted(set(row[side + '_excludes']))
                if row.get(side + '_includes'):
                    row[side + '_includes'] = sorted(set(row[side + '_includes']))
                if row[side + '_status'] == 'supported' and (row[side + '_excludes'] or row.get(side + '_includes')):
                    row[side + '_status'] = 'conditional'
        overrides = document['overrides']
        if not isinstance(overrides, dict):
            raise ValueError('机型差异必须是对象')
        if refresh:
            departed = scope_member_ids(old_scope) - scope_member_ids(actual)
            overrides = {mid: rules for mid, rules in overrides.items() if mid not in {str(value) for value in departed}}
        for model, changes in overrides.items():
            if str(int(model)) != model or int(model) not in scope_member_ids(actual):
                raise ValueError('差异机型不在所选范围内')
            if not isinstance(changes, dict):
                raise ValueError('机型差异格式无效')
            for key, rule in changes.items():
                if key not in keys or not isinstance(rule, dict) or set(rule) - RULE_FIELDS:
                    raise ValueError('机型差异引用无效条目或字段')
                validate_rule(rule)
        from app.services.probe_review import normalize_review_items
        review = {}
        if 'review_items' in document:
            review['review_items'] = normalize_review_items(document['review_items'], keys)
        if 'review_sources' in document:
            review['review_sources'] = document['review_sources']
        return {'scope': actual, 'rows': rows, 'overrides': overrides, **review,
                **{key: document[key] for key in ('template_revision', 'template_version') if key in document}}
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise HTTPException(422, f'探头配置格式无效：{error}') from error


def validate_rule(rule):
    if rule.get('priority') not in PRIORITIES:
        raise ValueError('优先级标记无效')
    for field in ('defined_status', 'current_status'):
        if field in rule and rule[field] not in STATUSES:
            raise ValueError(f'{field} 必须是支持、条件支持、不支持或待确认')
    for side in ('current', 'defined'):
        if rule.get(side + '_includes') and rule.get(side + '_excludes'):
            raise ValueError('同一规则请使用限定应用或排除应用其中一种')
    for field in ('defined_excludes', 'current_excludes', 'defined_tender', 'current_tender', 'defined_includes', 'current_includes'):
        if field in rule and (not isinstance(rule[field], list) or not all(isinstance(v, str) and v.strip() for v in rule[field])):
            raise ValueError('应用范围必须是非空名称的数组；清空请使用 []')
    if 'notes' in rule and (not isinstance(rule['notes'], str) or len(rule['notes']) > 4000):
        raise ValueError('说明格式无效或过长')


def legacy_excludes(value):
    if not value:
        return []
    try:
        parsed = json.loads(value)
        result = parsed.get('excludes', []) if isinstance(parsed, dict) else parsed
        return result if isinstance(result, list) and all(isinstance(v, str) for v in result) else []
    except (ValueError, TypeError):
        return []


async def initial_document(db, scope):
    """Keep legacy differences as unconfirmed draft values; never infer consensus."""
    cat = await catalog(db)
    rows, overrides = {}, {}
    legacy = list((await db.scalars(select(ProductProbeConfig).where(
        ProductProbeConfig.product_model_id.in_(scope_member_ids(scope))))).all())
    for cfg in legacy:
        variants = [v['id'] for v in cat['variants'] if v['probe_model_id'] == cfg.probe_model_id] or [None]
        for variant in variants:
            row = {'probe_model_id': cfg.probe_model_id, 'variant_id': variant, 'feature_id': cfg.feature_id,
                   'defined_status': 'pending', 'current_status': 'pending', 'defined_excludes': [], 'current_excludes': [], 'notes': '', 'priority': None}
            key = row_key(row)
            rows[key] = row
            overrides.setdefault(str(cfg.product_model_id), {})[key] = {
                'defined_status': cfg.defined_status, 'current_status': cfg.current_status,
                'defined_excludes': legacy_excludes(cfg.defined_excludes),
                'current_excludes': legacy_excludes(cfg.current_excludes),
                'priority': cfg.priority,
                'notes': f'历史数据待核对；{cfg.notes or ""}',
            }
    return await sync_config_materials(db, {'scope': scope, 'rows': list(rows.values()), 'overrides': overrides}, cat)


def application_name_key(value):
    return unicodedata.normalize('NFKC', value).strip().casefold()


# Historical imports saved the evidence cell together with its derived complement.
# Project only that exact shape, when its effective set agrees with the category.
_LEGACY_INCLUDE_EVIDENCE = re.compile(
    r'^现状依据：(V[56]现状|V10)![A-Z]{1,3}[1-9][0-9]* √\s*'
    r'\((?P<apps>[^()；。]+(?:\(深\)[^()；。]*)?)\)'
    r'(?:（[0-9.]+）)?(?:；.*)?$'
)


def restore_source_includes(row, applications):
    if ('current_includes' in row or row.get('current_status') != 'conditional'
            or not row.get('current_excludes')):
        return
    match = _LEGACY_INCLUDE_EVIDENCE.fullmatch(row.get('notes', ''))
    if not match:
        return
    tokens = [v.strip() for v in re.split('[、，,]', match['apps'])]
    if any(not re.fullmatch(r'[一-龥A-Za-z0-9/]+(?:\(深\))?', v)
           or any(flag in v for flag in ('除', '支持', '招标', '应用', '未', '待', '仅', '所有'))
           or v.lower() == 'all' for v in tokens):
        return
    included = {application_name_key(v) for v in tokens}
    excluded = {application_name_key(v) for v in row['current_excludes']}
    known = {application_name_key(v) for v in applications}
    if not (included & known) or included & excluded or known - included - excluded:
        return
    row['current_includes'] = sorted(set(tokens))
    row['current_excludes'] = []


def project_source_includes(document, cat):
    categories = {p['id']: str(p['category_id']) for p in cat['probes']}
    for row in document['rows']:
        apps = cat.get('applications', {}).get(categories.get(row['probe_model_id']), [])
        restore_source_includes(row, apps)


def effective_probe_rule(row, override):
    rule = {**row, **override}
    for side in ('defined', 'current'):
        includes, excludes = side + '_includes', side + '_excludes'
        if override.get(includes) and excludes not in override:
            rule[excludes] = []
        if excludes in override and includes not in override:
            rule[includes] = []
    return rule


def resolve_template_definitions(document, cat):
    """Fill the full matrix from committed template rows without touching model exceptions."""
    document = deepcopy(document)
    project_source_includes(document, cat)
    templates = {(t['category_id'], t['feature_id']): t for t in cat['templates']}
    probes = {p['id']: p for p in cat['probes']}
    old = {row_key(r): r for r in document['rows']}
    identities = list(dict.fromkeys((r['probe_model_id'], r.get('variant_id')) for r in document['rows']))
    output = []
    for probe_id, variant_id in identities:
        if probe_id not in probes:
            # Keep broken identities visible for validation instead of deleting them.
            output.extend(r for r in document['rows'] if r['probe_model_id'] == probe_id and r.get('variant_id') == variant_id)
            continue
        known_features = {f['id'] for f in cat['features']}
        for feature in cat['features']:
            key = f"{probe_id}:{variant_id or 0}:{feature['id']}"
            row = deepcopy(old.get(key, {'probe_model_id': probe_id, 'variant_id': variant_id,
                'feature_id': feature['id'], 'current_status': 'pending', 'current_excludes': [], 'notes': '', 'priority': None}))
            row.setdefault('current_tender', [])
            template = templates.get((probes[probe_id]['category_id'], feature['id']))
            try:
                raw = json.loads(template['default_excludes']) if template and template.get('default_excludes') else []
                excludes = raw.get('excludes', []) if isinstance(raw, dict) else raw
                tender = raw.get('tender', []) if isinstance(raw, dict) else []
                includes = raw.get('includes', []) if isinstance(raw, dict) else []
                validate_rule({'defined_excludes': excludes, 'defined_tender': tender, 'defined_includes': includes})
                excludes = sorted(set(excludes))
            except (TypeError, ValueError) as error:
                raise HTTPException(422, f"模板应用定义无效：类别 {probes[probe_id]['category_id']}，功能 {feature['id']}") from error
            status = template['default_support'] if template else 'pending' if probes[probe_id]['category_id'] is None else 'unsupported'
            if status == 'supported' and (includes or excludes):
                status = 'conditional'
            if includes:
                row['defined_includes'] = sorted(set(includes))
            else:
                row.pop('defined_includes', None)
            row.update(defined_status=status,
                       defined_excludes=excludes, defined_tender=tender)
            output.append(row)
        output.extend(r for r in document['rows'] if r['probe_model_id'] == probe_id and r.get('variant_id') == variant_id and r['feature_id'] not in known_features)
    document['rows'] = output
    document['template_revision'] = signature(cat['templates'])
    document['template_version'] = cat['template_version']
    return document


async def ensure_no_overlap(db, document, workspace_id=None):
    ids = scope_member_ids(document['scope'])
    for other in (await db.scalars(select(ProbeWorkspace))).all():
        if other.id == workspace_id:
            continue
        # Both the live membership and pending scope reserve their own models.
        for value in (other.published_data, other.draft_data):
            if value and ids.intersection(scope_member_ids(json.loads(value)['scope'])):
                raise HTTPException(409, f'机型已属于共同总集 {other.id}（{other.name}），请打开已有总集维护，避免重复配置')


def config_gate(value):
    """Preserve special/unknown source marks instead of inventing support."""
    value = normalize_business_name(value).replace('∆', 'Δ')
    if value in {'X', 'O', 'Δ'}:
        return 'supported'
    if value.upper() == 'N/A':
        return 'not_applicable'
    return 'pending'


async def reserve_members(db, item, document, *, published=False):
    ids = scope_member_ids(document['scope'])
    if not published and item.published_data:
        ids.update(scope_member_ids(json.loads(item.published_data)['scope']))
    await db.execute(delete(ProbeWorkspaceMember).where(ProbeWorkspaceMember.workspace_id == item.id))
    db.add_all(ProbeWorkspaceMember(model_id=mid, workspace_id=item.id) for mid in sorted(ids))
    try:
        await db.flush()
    except IntegrityError as error:
        await db.rollback()
        raise HTTPException(409, '机型已被其他总集占用，请刷新并复用已有总集') from error


def calculate_results(document, snapshots, cat):
    probes = {p['id']: p for p in cat['probes']}
    variants = {v['id']: v for v in cat['variants']}
    features = {f['id']: f for f in cat['features']}
    models = {m['id']: m for snap in snapshots.values() for m in snap['models']}
    results = []
    for mid in document['scope']['model_ids']:
        items = [item for snap in snapshots.values() for item in snap['items'] if str(mid) in item.get('values', {})]
        for row in document['rows']:
            key = row_key(row)
            rule = effective_probe_rule(row, document['overrides'].get(str(mid), {}).get(key, {}))
            probe, feature = probes.get(row['probe_model_id'], {}), features.get(row['feature_id'], {})
            variant = variants.get(row.get('variant_id'), {})
            identity_missing = not probe or not feature or bool(row.get('variant_id') and not variant)
            probe_items = [i for i in items if i['category'] == 'Probes' and (
                (i['id'] == variant['config_item_id'] if variant.get('config_item_id') else variant.get('ipn') and i.get('ipn') == variant['ipn']) or
                (not row.get('variant_id') and i.get('rd_name') == probe.get('name')))] if not identity_missing else []
            feature_items = [i for i in items if (
                i['id'] == feature.get('config_item_id') if feature.get('config_item_id')
                else bool(feature.get('ipn')) and i.get('ipn') == feature['ipn'])] if not identity_missing else []
            sources = {'probe': probe_items[0]['values'][str(mid)] if len(probe_items) == 1 else {},
                       'feature': feature_items[0]['values'][str(mid)] if len(feature_items) == 1 else {}}
            result = {'key': key, 'model_id': mid, 'model_name': models.get(mid, {}).get('name', str(mid)),
                      'probe_name': probe.get('name', f"探头 #{row['probe_model_id']}（身份缺失）"), 'ipn': variant.get('ipn'), 'feature_name': feature.get('name', f"功能 #{row['feature_id']}（身份缺失）"),
                      'source': sources, 'notes': rule.get('notes', ''),
                      'priority': rule.get('priority'),
                      'has_override': key in document['overrides'].get(str(mid), {})}
            for kind, value in sources.items():
                result[kind + '_configuration'] = ' · '.join(
                    f"{label}：{value.get(field) or '待确认'}" for label, field in
                    [('定义', 'final_config'), ('现状', 'current_config'), ('选型', 'selection_config')])
            for side, config_field in (('defined', 'final_config'), ('current', 'current_config')):
                status = rule.get(side + '_status', 'pending')
                gates = [config_gate(v.get(config_field)) for v in sources.values()]
                if 'not_applicable' in gates:
                    status, reason = 'not_applicable', '该机型主配置明确为 N/A'
                elif 'pending' in gates:
                    status, reason = 'pending', '主配置缺失、映射不唯一或标记待核对'
                else:
                    reason = '机型特有差异' if result['has_override'] else '共同总集'
                result[side + '_status'] = status
                result[side + '_reason'] = reason
                result[side + '_excludes'] = rule.get(side + '_excludes', [])
                result[side + '_tender'] = rule.get(side + '_tender', [])
                includes = rule.get(side + '_includes', [])
                if side + '_includes' in rule:
                    result[side + '_includes'] = includes
                if status in {'supported', 'conditional'}:
                    known = {application_name_key(v) for v in cat.get('applications', {}).get(str(probe.get('category_id')), [])}
                    for names, label in ((includes, '限定'), (result[side + '_excludes'], '排除')):
                        unknown = [app for app in names if application_name_key(app) not in known]
                        if unknown:
                            result[side + '_status'] = 'pending'
                            result[side + '_reason'] = f"{label}应用不在该探头类别的已确认应用范围内：{'、'.join(unknown)}"
                            break
                        if names:
                            result[side + '_status'] = 'conditional'
            results.append(result)
    return results


async def context(db, document, *, publishing=False, version_number=None):
    ids = document['scope']['model_ids']
    models = list((await db.scalars(select(ProductModel).where(ProductModel.id.in_(ids), active_model_filter()))).all())
    if len(models) != len(ids):
        raise HTTPException(409, '机型身份已变化，请重新核对范围')
    snapshots, numbers = {}, {}
    for sid in sorted({m.series_id for m in models}):
        if publishing:
            await ensure_no_pending_drafts(db, sid)
            numbers[str(sid)] = await resolve_version_number(db, sid, version_number)
        snapshots[str(sid)] = await build_series_snapshot(db, sid, include_probes=False)
    return snapshots, numbers, await catalog(db)


async def attach_published_probes(db, snapshot, replacement=None):
    """Normal configuration releases freeze applicable probe rules as well."""
    snapshot = deepcopy(snapshot)
    model_ids = {m['id'] for m in snapshot['models']}
    if not model_ids:
        return snapshot
    documents = {w.id: json.loads(w.published_data) for w in
                 (await db.scalars(select(ProbeWorkspace).where(ProbeWorkspace.published_data.isnot(None)))).all()}
    if replacement:
        documents[replacement[0]] = replacement[1]
    relevant = [(wid, doc) for wid, doc in documents.items() if model_ids.intersection(doc['scope']['model_ids'])]
    if relevant:
        cat = await catalog(db)
        snapshot['probe_configuration'] = []
        for wid, doc in relevant:
            scoped = deepcopy(doc)
            scoped['scope']['model_ids'] = sorted(model_ids.intersection(doc['scope']['model_ids']))
            snapshot['probe_configuration'].append({'workspace_id': wid, 'data': doc,
                'results': calculate_results(scoped, {'current': snapshot}, cat)})
    return snapshot


def document_diff(before, after):
    before = before or {'rows': [], 'overrides': {}}
    old, new = {row_key(r): r for r in before['rows']}, {row_key(r): r for r in after['rows']}
    return {'added': len(new.keys() - old.keys()), 'deleted': len(old.keys() - new.keys()),
            'modified': sum(old[k] != new[k] for k in old.keys() & new.keys()),
            'model_differences_changed': before['overrides'] != after['overrides'],
            'scope_changed': before.get('scope') != after['scope']}
