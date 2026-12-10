"""Evidence attached to pending probe/feature decisions in a workspace draft."""
import hashlib
import json

CATEGORIES = {'conflict', 'evidence', 'material'}
DECISIONS = {'supported', 'conditional', 'unsupported'}


def make_review_item(category, probe, feature_id, reason, source, evidence, keys=(), suggested_status=None, feature=None):
    # Decisions remain identifiable across repeated imports and material remaps.
    identity = json.dumps([probe, feature_id, feature, source], ensure_ascii=False)
    item = {'id': hashlib.sha256(identity.encode()).hexdigest(), 'category': category,
            'probe': probe, 'feature_id': feature_id, 'reason': reason, 'source': source,
            'evidence': evidence, 'keys': list(dict.fromkeys(keys))}
    if feature:
        item['feature'] = feature
    if suggested_status:
        item['suggested_status'] = suggested_status
    return item


def normalize_review_items(items, row_keys):
    if not isinstance(items, list) or len(items) > 20000:
        raise ValueError('待核对清单数量无效')
    seen = set()
    normalized = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get('category'), str) or item['category'] not in CATEGORIES:
            raise ValueError('待核对类别无效')
        for key, limit in [('id', 160), ('probe', 500), ('reason', 4000), ('source', 2000), ('evidence', 8000)]:
            val = item.get(key)
            if not isinstance(val, str) or (key != 'evidence' and not val.strip()) or len(val) > limit:
                raise ValueError(f'待核对字段 {key} 无效')
        if item['id'] in seen:
            raise ValueError('待核对清单包含重复条目')
        seen.add(item['id'])
        fid, label = item.get('feature_id'), item.get('feature')
        if fid is not None and type(fid) is not int:
            raise ValueError('待核对功能编号无效')
        if label is not None and (not isinstance(label, str) or len(label) > 500):
            raise ValueError('待核对功能名称无效')
        if fid is None and not label:
            raise ValueError('缺少待核对功能')
        suggested = item.get('suggested_status')
        if suggested is not None and (not isinstance(suggested, str) or suggested not in DECISIONS):
            raise ValueError('待核对建议状态无效')
        keys = item.get('keys')
        if not isinstance(keys, list) or len(keys) > 20000 or not all(
            isinstance(k, str) and len(k) <= 100 and k.rsplit(':', 1)[-1] == str(fid) for k in keys
        ):
            raise ValueError('待核对单元格身份无效')
        live = list(dict.fromkeys(k for k in keys if k in row_keys))
        entry = {k: item[k] for k in ('id', 'category', 'probe', 'reason', 'source', 'evidence')}
        entry['feature_id'] = fid
        entry['keys'] = live
        for key in ('feature', 'suggested_status'):
            if item.get(key):
                entry[key] = item[key]
        if keys and set(live) != set(keys):
            entry['category'] = 'material'
        normalized.append(entry)
    return normalized
