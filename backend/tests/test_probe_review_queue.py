import pytest
from app.services.probe_review import make_review_item, normalize_review_items
from test_probe_workspace import harness, create


def test_review_item_keeps_evidence_when_material_disappears():
    item = make_review_item('conflict', 'P', 2, '两份资料不同', '表!B1', '原文', ['1:3:2'])
    moved, = normalize_review_items([item], set())
    assert moved['category'] == 'material' and moved['keys'] == []
    assert moved['evidence'] == '原文'
    with pytest.raises(ValueError):
        normalize_review_items([item, item], {'1:3:2'})


@pytest.mark.asyncio
async def test_seed_is_revision_safe_idempotent_and_old_drafts_keep_review(tmp_path, monkeypatch):
    client, sessions, engine, source = await harness(tmp_path, monkeypatch)
    async with client:
        w = await create(client)
        base = f"/api/probes/workspaces/{w['id']}"
        row = w['data']['rows'][0]
        key = f"{row['probe_model_id']}:{row['variant_id']}:{row['feature_id']}"
        item = make_review_item('conflict', 'P', row['feature_id'], '资料不一致', '表!A1', '√', [key])
        payload = {'revision': w['revision'], 'source_digest': 'a'*64, 'items': [item]}
        r = await client.post(base + '/review-seed', json=payload)
        assert r.status_code == 200, r.text
        seeded = (await client.get(base)).json()
        assert seeded['data']['rows'] == w['data']['rows']
        assert seeded['data']['review_items'] == [item]
        assert (await client.put(base + '/draft', json={'revision': seeded['revision'], 'data': w['data']})).status_code == 200
        saved = (await client.get(base)).json()
        assert saved['data']['review_items'] == [item]
        saved['data']['review_items'] = []
        r = await client.put(base + '/draft', json={'revision': saved['revision'], 'data': saved['data']})
        assert r.status_code == 200
        replay = await client.post(base + '/review-seed', json=payload)
        assert replay.status_code == 200 and replay.json()['added'] == 0
        assert (await client.get(base)).json()['data']['review_items'] == []
    await engine.dispose()


def test_report_matches_full_variant_identity_and_keeps_unbound_gray_cells():
    from scripts.import_probe_review_report import ReviewReport, report_items
    report = ReviewReport()
    report.feed('<h2>T6</h2><h3>支持状态或应用条件待核对</h3>'
                '<table><tr><td>P1V</td><td>成像</td><td>冲突</td><td>T6!G5 √</td></tr></table>'
                '<ul><li>P1X　G7 成像</li></ul><h2>核对原件</h2><ul><li>原件</li></ul>')
    w = {'data': {'rows': [{'probe_model_id': 1, 'variant_id': i, 'feature_id': 3} for i in [1, 2]]}}
    cat = {'features': [{'id': 3, 'name': '成像'}],
           'variants': [{'id': 1, 'internal_model': 'P1'}, {'id': 2, 'internal_model': 'P1V'}]}
    known, unmatched = report_items(report.sections['T6'], w, cat, '受控清单')
    assert known['keys'] == ['1:2:3'] and known['source'].endswith('T6!G5')
    assert unmatched['keys'] == [] and unmatched['category'] == 'material'


@pytest.mark.parametrize('invalid', [{'category': []}, {'suggested_status': []}, {'id': 'x'*161}])
def test_invalid_review_fields_rejected(invalid):
    item = make_review_item('conflict', 'P', 2, '冲突', '表!B1', '原文')
    with pytest.raises(ValueError):
        normalize_review_items([{**item, **invalid}], set())
