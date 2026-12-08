"""Editable QA workbook with read-only preview and transactional draft intake."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import re
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import bindparam, text

from app.models.knowledge import KnowledgeQuestionIntake
from app.services.knowledge_answer_drafts import capture_sources
from app.services.knowledge_content import validate_office_package
from app.services.knowledge_qa import (
    KnowledgeQaError, _checked_question_text, _require_monotonic_question_ids,
    ensure_question, get_question, list_questions, normalize_question, save_answer_draft,
)
from app.services.knowledge_scope import (
    KnowledgeScopeError, a_only_question, compatible_scope_keys, infer_question_scope, resolve_query_scope,
    resolve_search_scope, scope_key,
)
from app.services.knowledge_sources import CitationSourceError, citation_evidence

ARCHIVE = '问答档案'
INTAKE = '批量提问'
ARCHIVE_HEADERS = ('问题 ID', '问题', '答案全文', '答案版本', '草稿修订号', '市场', '完整机型', '软件版本',
                   '国家', '机型 ID', '原文出处', '状态', '适用范围', '导出校验')
INTAKE_HEADERS = ('问题', '机型', '市场', '软件版本', '答案', '原文出处', '缺件')
MARKET_LABELS = {'domestic': '国内', 'overseas': '海外'}
CITATION_LINE = re.compile(r'资料\s+([1-9]\d*)\s*\|\s*(.*?)\s*\|\s*(?:第\s*([1-9]\d*)\s*页|片段\s+([1-9]\d*))\s*\|\s*([0-9a-f]{64})')
XLSX_MEDIA_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
MAX_UPLOAD_BYTES = 16 * 1024 * 1024


class KnowledgeWorkbookError(ValueError):
    pass


class KnowledgeWorkbookConflict(KnowledgeWorkbookError):
    pass


def _digest(value) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _archive_row(item, answer, citations, *, published):
    scope = item['scope'] or {}
    intake = item.get('intake') or {}
    hints = intake.get('scope') or {}
    location = '\n'.join(' · '.join(str(part) for part in (
        f"资料 {citation['document_id']}", citation.get('document_title') or citation.get('file_name'),
        citation.get('version'), citation.get('source_ref'), citation.get('sha256') or citation.get('version_id'),
    ) if part) for citation in citations)
    proper_scope = '已登记' if scope else '范围待核实'
    if intake.get('missing_material'):
        proper_scope += f" · {intake['missing_material']}"
    market = scope.get('market') or hints.get('market')
    return (
        item['id'], answer.get('question_text', item['question_text']), answer.get('answer_text', ''),
        (item['answer'] or {}).get('version', 0), (item['draft'] or {}).get('revision', 0),
        MARKET_LABELS.get(market, market), scope.get('model_name') or hints.get('model_name'),
        scope.get('software_version') or hints.get('software_version'), scope.get('country'),
        scope.get('product_model_id') or hints.get('product_model_id'), location or None,
        '已发布' if published else '草稿' if item['draft'] or answer.get('review_status') == 'draft' else '待补答案',
        proper_scope, _digest([
            item['id'], item['scope'], item.get('intake'), item['status'], item['question_text'],
            answer.get('question_text'), answer.get('answer_text'), item['alias_questions'], citations,
            (item['answer'] or {}).get('version', 0), (item['draft'] or {}).get('revision', 0),
            answer.get('source_changed', False),
        ]),
    )


def _sheet(workbook, name, headers, widths, editable, rows):
    sheet = workbook.create_sheet(name)
    sheet.append(headers)
    for cell, width in zip(sheet[1], widths, strict=True):
        sheet.column_dimensions[cell.column_letter].width = width
        cell.fill = PatternFill('solid', fgColor='1E3A56')
        cell.font = Font(name='Arial', color='FFFFFF', bold=True, size=10)
    for row in rows:
        sheet.append(row)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = 's'
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.font = Font(name='Arial', size=10, color='172B42' if cell.column in editable else '556677')
            if cell.column in editable:
                cell.fill = PatternFill('solid', fgColor='F0F6FD')
        sheet.row_dimensions[sheet.max_row].height = 40
    sheet.freeze_panes = 'B2'
    sheet.auto_filter.ref = f'A1:{get_column_letter(len(headers))}{sheet.max_row}'
    return sheet


def build_workbook(rows):
    workbook = Workbook()
    workbook.remove(workbook.active)
    archive = _sheet(workbook, ARCHIVE, ARCHIVE_HEADERS, (11, 40, 70, 12, 14, 12, 23, 16, 10, 11, 52, 15, 30, 12),
                     {2, 3}, rows)
    archive.column_dimensions['N'].hidden = True
    _sheet(workbook, INTAKE, INTAKE_HEADERS, (45, 24, 12, 16, 66, 58, 42),
           set(range(1, 8)), [(None,) * len(INTAKE_HEADERS)])
    guide = workbook.create_sheet('填写说明')
    guide.column_dimensions['A'].width = 120
    for line in (
        '问答档案只编辑「问题」和「答案全文」。每行使用导出时的 ID、版本和范围。',
        '批量提问每行写一个问题。机型、市场、软件版本可留空，市场可填国内或海外。同名机型可用机型 ID。',
        '原文出处每行一条。格式为 资料 ID | 文档版本 | 第 N 页（或片段 N） | 原件 SHA-256。',
        '待回填的工作簿可以交给助手查原文。缺件列记录缺失来源或冲突。空白答案进入待补答案。',
        '导入先预览。存在冲突或无效项时，修正工作簿后重新预览。确认只保存为待确认草稿或待补问题。',
    ):
        guide.append([line])
        guide.cell(guide.max_row, 1).alignment = Alignment(wrap_text=True, vertical='center')
        guide.row_dimensions[guide.max_row].height = 28
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


async def export_workbook(db, **filters):
    # Keep all pages on the same database snapshot.
    await db.execute(text('BEGIN'))
    rows = []
    try:
        while True:
            page, total = await list_questions(db, skip=len(rows), limit=200, **filters)
            for item in page:
                rows.append(await _export_row(db, item, published=item['status'] == 'answered' and (
                    filters.get('status') == 'answered' or not item['draft'])))
            if len(rows) >= total or not page:
                break
    finally:
        await db.rollback()
    return rows


async def _export_row(db, item, *, published):
    answer = (item['answer'] if published else item['draft'] or item['answer']) or {}
    citations = answer.get('source_versions')
    if citations is None:
        references = answer.get('citations') or []
        citations = await capture_sources(db, references)
        for captured, reference in zip(citations, references, strict=True):
            if reference.get('version_id'):
                captured['sha256'] = reference['version_id']
    return _archive_row(item, answer, citations, published=published)


def parse_workbook(data):
    try:
        validate_office_package(data, '.xlsx')
        workbook = load_workbook(BytesIO(data), read_only=True, keep_links=False)
    except (ValueError, KeyError, OSError, BadZipFile, InvalidFileException, SyntaxError) as exc:
        raise KnowledgeWorkbookError('无法读取 XLSX，请使用系统导出的工作簿') from exc
    try:
        if not {ARCHIVE, INTAKE}.issubset(workbook.sheetnames):
            raise KnowledgeWorkbookError('请使用系统导出的工作簿，保留「问答档案」和「批量提问」两页')
        rows = []
        for name, headers in ((ARCHIVE, ARCHIVE_HEADERS), (INTAKE, INTAKE_HEADERS)):
            sheet = workbook[name]
            incoming = sheet.iter_rows()
            if tuple(cell.value for cell in next(incoming, ())) != headers:
                raise KnowledgeWorkbookError(f'「{name}」的列与导出模板不符')
            for number, cells in enumerate(incoming, 2):
                if not any(cell.value is not None for cell in cells):
                    continue
                formula = any(cell.data_type in ('f', 'e') for cell in cells)
                values = tuple(cell.value for cell in cells)
                rows.append((name, number, values, formula))
        return rows
    except (ValueError, KeyError, OSError, SyntaxError) as exc:
        if isinstance(exc, KnowledgeWorkbookError):
            raise
        raise KnowledgeWorkbookError('工作表内容无法解析') from exc
    finally:
        workbook.close()


def _string(value, label, limit, *, required=False):
    if value is None and not required:
        return ''
    if (not isinstance(value, str) or (required and not value.strip()) or len(value) > limit
            or ILLEGAL_CHARACTERS_RE.search(value)):
        raise KnowledgeWorkbookError(f'{label}须为文本，最多 {limit} 字')
    return value.replace('\r\n', '\n').strip()


async def _intake_scope(db, question, model, market, version):
    market = {v: k for k, v in MARKET_LABELS.items()}.get(market, market)
    if market not in ('', 'domestic', 'overseas'):
        raise KnowledgeWorkbookError('市场须填写国内或海外，也可留空')
    scope = {key: value for key, value in (('market', market), ('software_version', version)) if value}
    if model:
        if model.isdecimal() and len(model) <= 9:
            scope['product_model_id'] = int(model)
        else:
            rows = (await db.execute(text('''SELECT p.id, s.name FROM product_models p
                JOIN product_series s ON s.id=p.series_id WHERE p.name=:model COLLATE NOCASE'''),
                {'model': model})).all()
            matches = [row.id for row in rows if (not market or row.name.casefold().endswith('-china' if market == 'domestic' else '-oversea'))]
            if len(matches) != 1:
                raise KnowledgeWorkbookError('机型无法唯一匹配，请填写完整机型与市场或机型 ID')
            scope['product_model_id'] = matches[0]
    inferred = await infer_question_scope(db, question, scope)
    partial = await resolve_search_scope(db, inferred)
    if a_only_question(partial.get('model_name', '')):
        raise KnowledgeWorkbookError('A 系列超出当前维护范围')
    return partial, await resolve_query_scope(db, partial)


async def _citations(db, value, pdf_pages):
    citations = []
    for line in filter(str.strip, value.splitlines()):
        if len(citations) >= 50:
            raise KnowledgeWorkbookError('每条问题最多填写 50 条原文出处')
        match = CITATION_LINE.fullmatch(line.strip())
        if not match:
            raise KnowledgeWorkbookError('原文出处格式须为 资料 ID | 文档版本 | 第 N 页或片段 N | 原件 SHA-256')
        document_id, version, page, chunk, digest = match.groups()
        if any(len(number) > 9 for number in (document_id, page or '', chunk or '')):
            raise KnowledgeWorkbookError('原文编号超出范围')
        doc = (await db.execute(text('SELECT version FROM knowledge_documents WHERE id=:id'),
                                {'id': int(document_id)})).one_or_none()
        if doc is None or (doc.version or '') != version:
            raise KnowledgeWorkbookError('资料版本与登记记录不一致')
        original = await citation_evidence(db, int(document_id), digest, page=int(page) if page else None,
                                           chunk_id=int(chunk) if chunk else None, pdf_pages=pdf_pages)
        entry = {'document_id': int(document_id), 'source_ref': original['source_ref'], 'excerpt': None}
        if entry not in citations:
            citations.append(entry)
    return citations


async def _plan_rows(db, rows):
    planned = []
    targets = Counter(values[0] for sheet, _, values, _ in rows if sheet == ARCHIVE)
    wording = Counter()
    pdf_pages = {}
    for sheet, number, values, formula in rows:
        item = {'sheet': sheet, 'row': number, 'question': '', 'answer': '', 'status': 'invalid', 'message': ''}
        planned.append(item)
        try:
            if formula:
                raise KnowledgeWorkbookError('请填写文本或编号，工作簿公式和错误值不可导入')
            if sheet == ARCHIVE:
                identifier, question, answer = values[:3]
                if type(identifier) is not int or identifier < 1:
                    raise KnowledgeWorkbookError('问题 ID 必须来自系统导出')
                if targets[identifier] != 1:
                    raise KnowledgeWorkbookConflict('同一问题 ID 在工作簿中重复')
                existing = await get_question(db, identifier)
                if not existing:
                    raise KnowledgeWorkbookConflict('问题已删除，请重新导出')
                published = values[11] == '已发布' and existing['status'] == 'answered'
                current = await _export_row(db, existing, published=published)
                item.update(question_id=identifier, previous_question=current[1], previous_answer=current[2],
                            scope=existing['scope'] or (existing.get('intake') or {}).get('scope'))
                question = _string(question, '问题', 500, required=True)
                answer = _string(answer, '答案全文', 20000)
                item.update(question=question, answer=answer)
                if any((given if given != '' else None) != (expected if expected != '' else None)
                       for given, expected in zip(values[3:], current[3:], strict=True)):
                    raise KnowledgeWorkbookConflict('版本、适用范围或原文已变化，请重新导出，仅编辑问题和答案')
                item['baseline'] = current[-1]
                if (question, answer) == (current[1].replace('\r\n', '\n').strip(),
                                           current[2].replace('\r\n', '\n').strip()):
                    item.update(status='unchanged', message='内容一致')
                    continue
                if published and existing['draft']:
                    raise KnowledgeWorkbookConflict('该问题已有待确认草稿，请从待确认页导出并修订草稿')
                if a_only_question(existing['question_text']):
                    raise KnowledgeWorkbookError('A 系列超出当前维护范围')
                if not answer:
                    raise KnowledgeWorkbookError('已有档案的答案全文不能为空')
                if (existing['draft'] or {}).get('source_changed') or (existing['answer'] or {}).get('basis_changed'):
                    raise KnowledgeWorkbookConflict('原文已变化，请先在系统中核对引用')
                await _checked_question_text(db, existing, question)
                item.update(status='update', message='保存为待确认草稿', expected_version=current[3], expected_draft_revision=current[4],
                            target=[scope_key(existing['scope']), normalize_question(question)])
            else:
                question = _string(values[0], '问题', 500, required=True)
                answer = _string(values[4], '答案', 20000)
                item.update(question=question, answer=answer)
                model = str(values[1]) if type(values[1]) is int else _string(values[1], '机型', 100)
                scope, resolved = await _intake_scope(db, question, model,
                                                     _string(values[2], '市场', 20), _string(values[3], '软件版本', 80))
                source = _string(values[5], '原文出处', 12000)
                missing = _string(values[6], '缺件', 4000)
                citations = await _citations(db, source, pdf_pages)
                dst = scope_key(resolved)
                keys = await compatible_scope_keys(db, resolved, overlap=True) if resolved else ['']
                conflict = await db.scalar(text('''SELECT 1 FROM knowledge_questions
                    WHERE scope_key IN :keys AND normalized_question=:wording
                    UNION ALL SELECT 1 FROM knowledge_question_phrasings
                    WHERE scope_key IN :keys AND normalized_phrasing=:wording LIMIT 1
                ''').bindparams(bindparam('keys', expanding=True)), {'keys': keys, 'wording': normalize_question(question)})
                if conflict:
                    raise KnowledgeWorkbookConflict('同一范围已有此问题或别名，请导出原档案后按 ID 修改')
                item.update(status='new', message='新增待确认草稿' if answer else '加入待补答案',
                            scope=scope, canonical_scope=resolved, missing_material=missing, citations=citations,
                            source_versions=await capture_sources(db, citations),
                            target=[dst, normalize_question(question)])
            if a_only_question(question) or len(normalize_question(question)) < 2:
                raise KnowledgeWorkbookError('问题过短或超出当前维护范围')
            wording[tuple(item['target'])] += 1
        except (KnowledgeWorkbookConflict, KnowledgeQaError, CitationSourceError) as exc:
            item.update(status='conflict', message=str(exc))
        except (KnowledgeWorkbookError, KnowledgeScopeError) as exc:
            item.update(status='invalid', message=str(exc))
    for item in planned:
        if item['status'] in ('new', 'update') and wording[tuple(item['target'])] > 1:
            item.update(status='conflict', message='同一范围有重复问题，请保留一行')
    return planned


def _report(rows, data):
    counts = {status: sum(row['status'] == status for row in rows)
              for status in ('new', 'update', 'unchanged', 'conflict', 'invalid')}
    return {'rows': rows, 'counts': counts, 'can_apply': bool(counts['new'] or counts['update']) and not (counts['conflict'] or counts['invalid']),
            'fingerprint': _digest([sha256(data).hexdigest(), rows])}


async def preview_workbook(db, rows, data):
    await _require_monotonic_question_ids(db)
    return _report(await _plan_rows(db, rows), data)


async def apply_workbook(db, rows, data, fingerprint):
    await db.execute(text('BEGIN IMMEDIATE'))
    try:
        report = await preview_workbook(db, rows, data)
        if report['fingerprint'] != fingerprint or not report['can_apply']:
            raise KnowledgeWorkbookConflict('预览已变化或含未通过的行，请重新预览')
        if any(item['status'] == 'new' for item in report['rows']):
            await db.run_sync(lambda session: KnowledgeQuestionIntake.__table__.create(session.connection(), checkfirst=True))
        for item in report['rows']:
            if item['status'] == 'unchanged':
                continue
            if item['status'] == 'new':
                question_id = await ensure_question(db, item['question'], scope_key(item['canonical_scope']), count_ask=False)
                await db.execute(text('''INSERT INTO knowledge_question_intake (question_id, scope_json, missing_material)
                    VALUES (:id,:scope,:missing)'''), {'id': question_id, 'scope': json.dumps(item['scope'], ensure_ascii=False),
                                                     'missing': item['missing_material']})
            else:
                question_id = item['question_id']
            if item['answer']:
                await save_answer_draft(db, question_id, expected_version=item.get('expected_version', 0),
                    expected_draft_revision=item.get('expected_draft_revision', 0), question_text=item['question'],
                    answer_text=item['answer'], change_note='从 Excel 工作簿导入', alias_questions=None,
                    citations=item.get('citations'), commit=False)
            item['question_id'] = question_id
        await db.commit()
        return {'saved': report['counts']['new'] + report['counts']['update'], 'counts': report['counts']}
    except Exception:
        await db.rollback()
        raise
