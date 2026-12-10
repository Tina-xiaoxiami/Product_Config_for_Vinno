"""Preview and selectively apply probe-by-feature source sheets to a saved draft."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import re
import unicodedata
from xml.etree import ElementTree

from fastapi import HTTPException
from openpyxl.cell.rich_text import CellRichText
from openpyxl.styles.colors import COLOR_INDEX

from app.services.probe_exclusion_rules import expand_exclusion_name
from app.services.probe_review import make_review_item
from app.services.probe_workspace import row_key, signature


# Match header labels against feature identities by name, independent of column order and database IDs.
FEATURE_NAMES = {
    'PView': '宽景成像(Pview)', 'TView': '梯形成像', 'Free 3D': '自由臂3D',
    '手动': '穿刺增强', '自动': '自动穿刺增强', 'VFlow': '高灵敏度彩色多普勒',
    'SMF': '超微细血流成像', 'Color 3D': '三维焕流成像', 'CBI': '造影成像',
    '常规造影': '造影成像', '输卵管容积造影': '输卵管容积造影', '心肌造影': '心肌造影',
    'EI': '应变式弹性成像', 'SWE': '剪切波弹性成像', 'SWEI': '剪切波弹性成像',
    'VATT': '超声衰减成像', 'STIC': '时间空间相关成像', 'Live Track': '智能多普勒追踪',
    'Multi Doppler': '多门多普勒', 'ECG': '心电信号', 'PWV': '脉搏波定量分析',
    'AMAS': '动脉僵硬度自动测量', 'Strain': '心肌应变成像', 'Stress echo': '负荷成像',
    'VAid carotid': '颈动脉自动检测分析', 'VAid breast': '乳腺自动检测分析',
    'VAid thyroid': '甲状腺自动检测分析', 'VAid liver': '肝脏自动检测分析',
    'VAid HRI': '自动肝肾比', 'VAid GB': '胆囊自动检测分析', 'VAid nerve': '神经自动检测分析',
}
SHEETS = {'V5现状': 'V5', 'V6现状': 'V6', 'V6': 'V6', 'V10': 'V10'}
SERIES_RE = re.compile(r'(?<![A-Z0-9])(?:VINNO\s*|V)(10|5|6)(?!\d)', re.I)
FIELDS = ('current_status', 'current_includes', 'current_excludes', 'current_tender')


def text(value):
    return unicodedata.normalize('NFKC', str(value if value is not None else '')).strip()


def feature_token(value):
    return ''.join(text(value).lower().split())


def material_token(value):
    return re.sub(r'(?<=[A-Z0-9])\(([VGX2])\)$', r'\1', text(value).upper())


def select_sheet(book, workspace_name, scope):
    scope_names = [*scope.get('groups', []), *scope.get('combinations', [])]
    families = set(SERIES_RE.findall(' '.join(scope_names))) or set(SERIES_RE.findall(workspace_name))
    sheets = [s for s in book if s.title in SHEETS and SHEETS[s.title][1:] in families]
    if len(families) != 1 or len(sheets) != 1:
        raise HTTPException(422, '原表工作表与当前总集的系列未唯一匹配，请核对文件和子系列范围')
    sheet = sheets[0]
    v10 = sheet.title == 'V10'
    header_row, probe_col = (5, 2) if v10 else (2, 3)
    if (text(sheet.cell(header_row, probe_col).value) != '探头'
            or text(sheet.cell(header_row, probe_col + 1).value) != '应用'
            or (v10 and text(sheet['D5'].value) != '发布版本')):
        raise HTTPException(422, '现状表缺少已知格式的探头、应用或版本表头')
    if sheet.max_row > 2000 or sheet.max_column > 150 or sheet.max_row * sheet.max_column > 80000:
        raise HTTPException(422, '现状表尺寸超出可预览范围，请核对有效行列')
    return sheet, header_row, probe_col


def theme_palette(book):
    if not book.loaded_theme:
        return []
    scheme = ElementTree.fromstring(book.loaded_theme).find('.//{*}clrScheme')
    if scheme is None:
        return []
    colors = {c.tag.split('}')[-1]: c[0].get('lastClr', c[0].get('val')) for c in scheme if len(c)}
    return [colors.get(k) for k in ('lt1','dk1','lt2','dk2','accent1','accent2','accent3','accent4','accent5','accent6','hlink','folHlink')]


def font_rgb(color, palette):
    if color is None or color.type == 'auto':
        return None
    if color.type == 'rgb':
        raw = color.rgb
    elif color.type == 'indexed' and 0 <= color.indexed < len(COLOR_INDEX):
        raw = COLOR_INDEX[color.indexed]
    elif color.type == 'theme' and 0 <= color.theme < len(palette):
        raw = palette[color.theme]
    else:
        return None
    if not raw or not re.fullmatch(r'(?:[0-9A-Fa-f]{2})?[0-9A-Fa-f]{6}', raw):
        return None
    channels = bytes.fromhex(raw[-6:])
    tint = color.tint
    return bytes(round(v*(1+tint) if tint < 0 else v*(1-tint)+255*tint) for v in channels).hex().upper()


def font_info(cell, palette):
    colors = [cell.font.color]
    if isinstance(cell.value, CellRichText):
        colors = [getattr(getattr(part, 'font', None), 'color', None) or cell.font.color
                  for part in cell.value if str(part).strip()]
    rgb = list(dict.fromkeys(font_rgb(color, palette) for color in colors))
    def gray(code):
        if code is None:
            return False
        v = bytes.fromhex(code)
        return max(v)-min(v) <= 8 and 0 < min(v) and max(v) < 252
    levels = {gray(code) for code in rgb}
    return ' / '.join('#'+s if s else '默认' for s in rgb), levels == {True}, len(levels) > 1


def apps_in(value, universe):
    value = text(value).replace('早中晚孕', '早孕、中孕、晚孕').replace('早\\中晚孕', '早孕、中孕、晚孕')
    names = [app for token in re.split(r'[,、]', value) if token.strip()
             for app in expand_exclusion_name(token.strip(), universe)]
    return sorted(set(names))


def read_rule(raw, gray, mixed, header, probe, apps, row_apps, formula):
    """Return a complete current-side patch or a concrete review reason."""
    rule = dict(current_status='supported', current_includes=[], current_excludes=[], current_tender=[])
    if formula or mixed:
        return None, '单元格含公式或灰字与其他颜色混排'
    if gray or raw in ('不支持', '未支持', '×'):
        return dict(rule, current_status='unsupported'), ''
    if '不支持' in raw or '未支持' in raw or re.search(r'未配置|不支持|未支持', header):
        return None, '支持标记与单元格或列表头的不支持说明冲突'
    if any(c in raw for c in ('?', '？', '--', '未配', '未开', '需要关', '没看到')):
        return None, '原文含待答问题或未确认条件'
    if '只有' in header:
        allowed = re.findall(r'[A-Z]+\d+-\d+[A-Z0-9]*', header.split('只有', 1)[1])
        if probe not in allowed:
            return None, '当前探头与表头限定探头不符'
    tender = '招标' in raw or '招标' in header
    if not (raw.startswith(('√', '✓')) or raw in ('招标应用支持', '招标应用', '招标支持', '招')):
        return None, '原文未给出可直接判定的支持状态'
    condition = re.sub(r'-招标(?:应用|模式)$', '', raw.lstrip('√✓').strip())
    if condition.lower() not in ('', '(all)', '(所有应用)', '(招标)', '招标应用', '招标支持', '招标应用支持', '招'):
        if not re.fullmatch(r'\(([^()]|\([^()]*\))+\)', condition):
            return None, '原文含多条限制或尚未识别的条件'
        content = condition[1:-1]
        exclude = content.startswith('除')
        values = apps_in(content.removeprefix('除'), apps)
        # An unfamiliar phrase must never become an application name.
        if not values or set(values) - set(apps):
            return None, '应用名称需要核对：' + '、'.join(sorted(set(values)-set(apps)))
        rule['current_excludes' if exclude else 'current_includes'] = values
    if tender:
        rule['current_tender'] = sorted(set(rule['current_includes'] or row_apps)-set(rule['current_excludes']))
        if not rule['current_tender']:
            return None, '招标支持适用应用未注明'
        # In a tender-only source cell there is no general support outside the listed applications.
        rule['current_includes'] = list(rule['current_tender'])
        rule['current_excludes'] = []
    if tender or '开关' in header or rule['current_includes'] or rule['current_excludes']:
        rule['current_status'] = 'conditional'
    return rule, ''


def catalog_index(catalog, document):
    variants = {v['id']: v for v in catalog['variants']}
    probes = {p['id']:p for p in catalog['probes']}
    cells = defaultdict(list)
    for row in document['rows']:
        variant = variants.get(row.get('variant_id'), {})
        probe = probes.get(row['probe_model_id'], {})
        label = variant.get('internal_model') if variant else probe.get('name')
        if label:
            cells[material_token(label),row['feature_id']].append((row, str(variant.get('ipn') or ''), probe))
    names = defaultdict(set)
    for feature in catalog['features']:
        names[feature_token(feature['name'])].add(feature['id'])
    for alias, canonical in FEATURE_NAMES.items():
        names[feature_token(alias)].update(names.get(feature_token(canonical), ()))
    return cells, names


def propose(entry, matches, protected, rule, reason):
    ipns = sorted({ipn for _, ipn, _ in matches})
    keys = [row_key(row) for row,_,_ in matches]
    entry.update(keys=keys, ipn=' / '.join(ipns), rule=rule)
    if not entry['raw']:
        entry.update(action='skip', reason='空白，保留原值')
        return
    category = 'conflict'
    if entry['feature_id'] is None:
        category, reason = 'evidence', '原表功能未唯一对应总集功能'
    elif not matches or len(ipns)>1 or ('' in ipns and len(matches)>1):
        category, reason = 'material', '探头与总集物料未唯一匹配'
    elif protected:
        entry.update(action='skip',reason='已有待核对项：'+protected['reason'])
        return
    elif rule and all(all((row.get(field) or []) == rule[field] for field in FIELDS) for row,_,_ in matches):
        entry.update(action='skip',reason='与草稿一致')
        return
    elif not reason:
        if all(row.get('current_status', 'pending')=='pending' and not any(row.get(f) for f in FIELDS[1:])
               for row,_,_ in matches):
            entry.update(action='update',reason='可填入现状')
            return
        reason = '已有现状或应用条件与原表不同'
    evidence = f"{entry['raw']}（字体 {entry['font']}） · {entry['header']}"
    entry['issue'] = make_review_item(category, entry['probe'], entry['feature_id'], reason, entry['source'],
                                      evidence, keys=keys if len(ipns)==1 else (), feature=entry['feature'],
                                      suggested_status=rule['current_status'] if rule else None)
    entry.update(action='review',reason=reason)
    if protected:
        entry.update(action='skip',reason='已有待核对项：'+protected['reason'])


def historical_preview(book, filename, workspace_name, document, catalog):
    sheet, header_row, probe_col = select_sheet(book, workspace_name, document['scope'])
    v10 = sheet.title == 'V10'
    cells, names = catalog_index(catalog, document)
    features = {f['id']: f['name'] for f in catalog['features']}
    by_key, by_pair = {}, {}
    for issue in document.get('review_items', []):
        for key in issue.get('keys', []):
            by_key[key] = issue
        by_pair[material_token(issue['probe']),issue.get('feature_id') or issue.get('feature')] = issue
    palette = theme_palette(book)
    title = text(sheet['A1'].value)
    wrong_title = not v10 and any('V'+f != SHEETS[sheet.title] for f in SERIES_RE.findall(title))
    columns = []
    for column in range(6, sheet.max_column+1):
        label = text(sheet.cell(header_row,column).value)
        if not label:
            continue
        header = label if v10 else (label+' '+text(sheet.cell(3,column).value)).strip()
        name = re.split(r'[(\n]',label,1)[0].strip()
        ids = names.get(feature_token(name), set())
        fid = next(iter(ids)) if len(ids)==1 else None
        columns.append((column,header,name,fid))
    if not any(fid is not None for _,_,_,fid in columns):
        raise HTTPException(422,'工作表未找到可识别的功能列，请核对原表格式')
    rows = []
    by_target = defaultdict(list)
    for idx in range(6 if v10 else 4,sheet.max_row+1):
        source_probe = text(sheet.cell(idx,probe_col).value)
        if not source_probe:
            continue
        # Source rows sometimes distinguish an explicitly excluded variant before the active one.
        parts = source_probe.splitlines()
        label = parts[-1] if len(parts)==2 and parts[0].endswith(('不支持','(不支持)')) else source_probe
        probe = material_token(re.sub(r'\((海外|探头导入后|注册变更完成后)\)$','', label))
        row_apps = apps_in(sheet.cell(idx,probe_col+1).value, ())
        version = text(sheet.cell(idx,4).value) if v10 else ''
        for column,header,name,fid in columns:
            cell = sheet.cell(idx,column)
            raw = text(cell.value)
            font,gray,mixed = font_info(cell,palette)
            matches = cells.get((probe,fid), [])
            existing = {}
            for match, _, _ in matches:
                current = {f:match.get(f, 'pending' if f == 'current_status' else []) for f in FIELDS}
                existing[signature(current)] = current
            known = by_pair.get((probe, fid or name)) or next((by_key[row_key(r)] for r,_,_ in matches if row_key(r) in by_key),None)
            app_names = set(row_apps)
            for _,_,p in matches:
                app_names.update(text(a) for a in catalog.get('applications',{}).get(str(p.get('category_id')), []))
            rule, reason = read_rule(raw,gray,mixed,header,probe,app_names,row_apps,cell.data_type=='f') if raw else (None,'')
            if wrong_title:
                reason = f'工作表名与页内标题不一致：{title}'
            elif '注册变更完成后' in source_probe or '探头导入后' in source_probe:
                reason = '尚需确认原表注明的注册或导入前提'
            entry = dict(cell=cell.coordinate, probe=probe, source_probe=source_probe, feature=features.get(fid,name),
                         feature_id=fid, header=header, raw=raw, font=font, version=version, existing=list(existing.values()),
                         source=f'{Path(filename).name} · {sheet.title}!{cell.coordinate}')
            propose(entry,matches,known,rule,reason)
            if entry['raw'] and fid is not None:
                by_target[probe,fid].append(entry)
            rows.append(entry)
    for group in by_target.values():
        if len(group)>1 and len({signature((e['rule'],e['action'],e['reason'])) for e in group})>1:
            for e in group:
                if e['action']=='update':
                    propose(e,cells[e['probe'],e['feature_id']],None,e['rule'],'同一探头功能的原表记录不一致')
    return dict(kind='historical', sheet=sheet.title, rows=rows)


def apply_historical_selection(document, rows, selected):
    entries = {e['cell']:e for e in rows if e['action'] in ('update','review')}
    if not selected or len(set(selected))!=len(selected) or not set(selected)<=entries.keys():
        raise HTTPException(422,'请选择预览中可填入或可加入待核对清单的条目')
    result = deepcopy(document)
    by_key = {row_key(row):row for row in result['rows']}
    issues = {issue['id']:issue for issue in result.get('review_items', [])}
    for key in selected:
        entry = entries[key]
        if entry['action']=='review':
            issue = entry['issue']
            issues[issue['id']] = issue
            continue
        evidence = f"现状依据：{entry['source']} {entry['raw']}，字体 {entry['font']}；{entry['header']}；探头 {entry['source_probe']}"
        if entry['version']:
            evidence += '；原表发布版本 '+entry['version']
        for target in entry['keys']:
            row = by_key[target]
            row.update(entry['rule'])
            row['notes'] = '\n'.join(filter(None,[row.get('notes'),evidence]))
    if issues:
        result['review_items'] = list(issues.values())
    return result
