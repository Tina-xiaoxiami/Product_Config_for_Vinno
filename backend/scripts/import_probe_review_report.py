"""Load a controlled probe review report into selected workspace drafts.

Run from backend: python -m scripts.import_probe_review_report REPORT
  --workspace V5=1 --workspace V6=2 --workspace V10=3 [--apply]
The default prints a read-only preview. Applying seeds review metadata only.
"""
import argparse
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

from app.services.probe_review import make_review_item


class ReviewReport(HTMLParser):
    """Read the report's section headings, source tables and unmatched-cell lists."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sections = defaultdict(list)
        self.heading = self.subheading = self.tag = None
        self.parts = []
        self.row = []

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('h2', 'h3', 'td', 'li'):
            self.tag, self.parts = tag, []

    def handle_data(self, data):
        if self.tag:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == self.tag:
            value = ''.join(self.parts).strip()
            if tag == 'h2':
                self.heading, self.subheading = value, None
            elif tag == 'h3':
                self.subheading = value
            elif tag == 'td':
                self.row.append(value)
            elif tag == 'li' and self.subheading:
                self._unmatched(value)
            self.tag = None
        if tag == 'tr' and self.row and self.subheading:
            if len(self.row) != 4:
                raise ValueError('待核对表须含探头、功能、原因和证据四列')
            probe, feature, reason, evidence = self.row
            if '物料号' in reason or '未匹配' in reason:
                category = 'material'
            elif '支持状态或应用条件' in self.subheading:
                category = 'conflict'
            else:
                category = 'evidence'
            ref = re.search(r'[^\s；;]+![A-Z]+[1-9]\d*', evidence)
            self.sections[self.heading].append((category, probe, feature, reason,
                                                 ref.group() if ref else self.heading, evidence, None))

    def _unmatched(self, value):
        probe, sep, cells = value.partition('　')
        if not sep:
            raise ValueError('待匹配原表行缺少探头和单元格')
        for cell in cells.split('、'):
            match = re.fullmatch(r'([A-Z]+[1-9]\d*)\s+(.+)', cell.strip())
            if not match:
                raise ValueError('无法识别待匹配功能单元格')
            pos, feature = match.groups()
            self.sections[self.heading].append(('material', probe, feature, '物料对应关系待核对',
                                                 f'{self.heading}现状!{pos}', '灰色字体，原表含义为不支持', 'unsupported'))


def normalized_name(value):
    return unicodedata.normalize('NFKC', str(value or '')).strip().upper()


def report_items(records, workspace, catalog, source):
    features = {f['name']: f['id'] for f in catalog['features']}
    variants = {v['id']: v for v in catalog['variants']}
    keys = defaultdict(list)
    for row in workspace['data']['rows']:
        variant = variants.get(row.get('variant_id'), {})
        name = normalized_name(variant.get('internal_model'))
        key = f"{row['probe_model_id']}:{row.get('variant_id') or 0}:{row['feature_id']}"
        keys[name, row['feature_id']].append(key)
    items = []
    for category, probe, feature, reason, position, evidence, suggested in records:
        fid = features.get(feature)
        if fid is None:
            raise ValueError(f'待核功能在当前目录中不存在：{feature}')
        row_keys = keys[normalized_name(probe), fid] if not suggested else []
        if not row_keys:
            category = 'material'
        items.append(make_review_item(category, probe, fid, reason, f'{source} · {position}',
                                      evidence, row_keys, suggested, feature))
    return items


def request_json(url, payload=None):
    data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    req = Request(url, data=data, headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=90) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--workspace', action='append', required=True, metavar='SECTION=ID')
    parser.add_argument('--api', default='http://127.0.0.1:8086/api/probes/workspaces')
    parser.add_argument('--apply', action='store_true')
    opts = parser.parse_args()
    report = ReviewReport()
    content = opts.report.read_bytes()
    report.feed(content.decode('utf-8-sig'))
    report.close()
    digest = hashlib.sha256(content).hexdigest()
    cat = request_json(opts.api + '/catalog')
    plans = {}
    for mapping in opts.workspace:
        label, workspace_id = mapping.split('=', 1)
        if not workspace_id.isdigit() or not report.sections.get(label) or workspace_id in plans:
            parser.error('工作区映射重复、编号无效或报告中无对应系列')
        url = opts.api + '/' + workspace_id
        workspace = request_json(url)
        if not re.match(re.escape(label) + r'(?:\s|系|$)', workspace['name'], re.I):
            parser.error(f"系列 {label} 与目标总集 {workspace['name']} 不符")
        items = report_items(report.sections[label], workspace, cat, opts.report.name)
        plans[workspace_id] = (url, {'revision': workspace['revision'], 'source_digest': digest, 'items': items})
        print(f"{workspace['name']}：{len(items)} 条，{sum(not i['keys'] for i in items)} 条无物料定位")
    if opts.apply:
        for workspace_id, (url, payload) in plans.items():
            receipt = request_json(url + '/review-seed', payload)
            saved = request_json(url)
            if digest not in saved['data'].get('review_sources', []):
                raise ValueError('回读未找到清单来源摘要')
            print(workspace_id, receipt)


if __name__ == '__main__':
    main()
