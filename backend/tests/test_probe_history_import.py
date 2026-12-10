import pytest
from fastapi import HTTPException
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from app.services.probe_history_import import historical_preview, apply_historical_selection


def fixture():
    book = Workbook()
    sheet = book.active
    sheet.title = 'V6现状'
    sheet.append(['探头功能现状'])
    sheet.append(['优先级', '类别', '探头', '应用', '肌骨应用', 'PView', 'VATT', 'EI'])
    sheet.append([])
    sheet.append(['标1', '凸阵', 'A-5P', '肝脏、甲状腺', '', '√', '√（甲状腺）', None])
    sheet['F4'].font = Font(color='FF7F7F7F')
    sheet['G4'].fill = PatternFill('solid', fgColor='FF7F7F7F')
    cat = {'features': [{'id': 11, 'name': '宽景成像(Pview)'}, {'id': 12, 'name': '超声衰减成像'},
                        {'id': 13, 'name': '应变式弹性成像'}],
           'probes': [{'id': 8, 'name': 'A-5', 'category_id': 1}],
           'variants': [{'id': 1, 'probe_model_id': 8, 'ipn': '1001', 'internal_model': 'A-5'},
                        {'id': 2, 'probe_model_id': 8, 'ipn': '1002', 'internal_model': 'A-5P'}],
           'applications': {'1': ['肝脏', '甲状腺']}}
    doc = {'rows': [{'probe_model_id': 8, 'variant_id': v, 'feature_id': f, 'current_status': 'pending'}
                    for v in [1, 2] for f in [11, 12, 13]], 'scope': {}, 'overrides': {}}
    return book, cat, doc


def preview(book, cat, doc):
    return historical_preview(book, '示例.xlsx', 'V6 系列', doc, cat)


def test_preview_and_select_only_exact_material_with_color_and_inclusion():
    book, cat, doc = fixture()
    rows = preview(book, cat, doc)['rows']
    by_cell = {r['cell']: r for r in rows}
    assert by_cell['F4']['rule']['current_status'] == 'unsupported'
    assert by_cell['F4']['font'] == '#7F7F7F'
    assert by_cell['G4']['rule']['current_includes'] == ['甲状腺']
    assert by_cell['H4']['action'] == 'skip'
    saved = apply_historical_selection(doc, rows, ['F4', 'G4'])
    assert saved['rows'][0] == doc['rows'][0]
    assert saved['rows'][3]['current_status'] == 'unsupported'
    assert saved['rows'][4]['current_includes'] == ['甲状腺']
    assert saved['rows'][5] == doc['rows'][5]
    assert doc['rows'][3]['current_status'] == 'pending'


def test_conflicting_notes_existing_records_and_duplicate_rows_stay_protected():
    book, cat, doc = fixture()
    sheet = book.active
    sheet['G4'] = '√（不支持）'
    doc['rows'][3]['current_status'] = 'supported'
    rows = preview(book, cat, doc)['rows']
    assert {r['cell'] for r in rows if r['action'] == 'review'} == {'F4', 'G4'}
    saved = apply_historical_selection(doc, rows, ['F4'])
    assert saved['rows'] == doc['rows'] and len(saved['review_items']) == 1
    assert preview(book, cat, saved)['rows'][0]['action'] == 'skip'
    doc['rows'][3]['current_status'] = 'pending'
    sheet.append(['标1','凸阵','A-5P','肝脏、甲状腺','','√'])
    assert all(r['action']=='review' for r in preview(book, cat, doc)['rows'] if r['cell'] in ('F4','F5'))


def test_wrong_series_headers_unmatched_and_pending_scope_are_never_writes():
    book, cat, doc = fixture()
    with pytest.raises(HTTPException):
        historical_preview(book, '表.xlsx', 'V5 系列', doc, cat)
    book.active['C4'] = 'A-5PV'
    rows = preview(book, cat, doc)['rows']
    assert rows[0]['issue']['category'] == 'material'
    with pytest.raises(HTTPException):
        apply_historical_selection(doc, rows, ['H4'])
    book.active.title = 'V5现状'
    book.active['A1'] = 'V6IQ 探头功能配置'
    book.active['C4'] = 'A-5P'
    rows = historical_preview(book, '表.xlsx', 'V5 系列', doc, cat)['rows']
    assert all(r['action'] != 'update' for r in rows)


@pytest.mark.asyncio
async def test_preview_selected_save_and_stale_replay(tmp_path, monkeypatch):
    import io
    import json
    from test_probe_workspace import harness, create

    client, sessions, engine, _ = await harness(tmp_path, monkeypatch)
    book = Workbook()
    sheet = book.active
    sheet.title = 'V10'
    sheet.append(['说明'])
    sheet.append([])
    sheet.append([])
    sheet.append(['演示'])
    sheet.append(['优先级','探头','应用','发布版本','肌骨应用','造影'])
    sheet.append(['1','P1a','心脏','1.2','', '√（心脏）'])
    stream = io.BytesIO()
    book.save(stream)
    files = {'file':('status.xlsx',stream.getvalue())}
    async with client:
        ws = await create(client)
        path = f"/api/probes/workspaces/{ws['id']}"
        before = ws['data']
        response = await client.post(path+'/import-preview', files=files)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result['sheet'] == 'V10' and result['rows'][0]['action'] == 'update'
        assert (await client.get(path)).json()['data'] == before
        form = {'revision':str(ws['revision']), 'signature':result['signature'], 'selected':json.dumps(['F6'])}
        bad = await client.post(path+'/historical-import', files=files, data={**form,'signature':'outdated'})
        assert bad.status_code == 409
        invalid = await client.post(path+'/historical-import', files=files, data={**form,'selected':'["Z99"]'})
        assert invalid.status_code == 422
        response = await client.post(path+'/historical-import',files=files,data=form)
        assert response.status_code == 200, response.text
        saved = response.json()
        assert saved['data']['rows'][0]['current_includes'] == ['心脏']
        assert saved['data']['overrides'] == before['overrides']
        assert saved['published_data'] is None
        assert (await client.post(path+'/historical-import',files=files,data=form)).status_code == 409
    await engine.dispose()


def test_tender_all_is_bounded_by_source_applications_not_catalog():
    book, cat, doc = fixture()
    cat['applications']['1'].append('其他应用')
    book.active['G4'] = '√(招标)'
    row = next(r for r in preview(book, cat, doc)['rows'] if r['cell']=='G4')
    assert row['rule']['current_tender'] == sorted(['肝脏','甲状腺'])
    assert row['rule']['current_includes'] == row['rule']['current_tender']
    book.active['D4'].value = None
    row = next(r for r in preview(book, cat, doc)['rows'] if r['cell']=='G4')
    assert row['action']=='review' and '应用未注明' in row['reason']


@pytest.mark.asyncio
async def test_legacy_conversion_cannot_remove_font_semantics():
    from app.api.probe_workspace import source_preview
    book, _, _ = fixture()
    with pytest.raises(HTTPException, match='保留字体') as err:
        await source_preview(None, None, book, '原表.xls')
    assert err.value.status_code == 422
