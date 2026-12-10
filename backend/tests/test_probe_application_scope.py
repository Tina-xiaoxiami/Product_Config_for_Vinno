import pytest
from app.services import probe_workspace as workspace
from test_probe_workspace import harness, create, edited, save


@pytest.mark.asyncio
async def test_inclusive_application_scope_roundtrip_and_model_override(tmp_path, monkeypatch):
    client, _, engine, _ = await harness(tmp_path, monkeypatch)
    async with client:
        initial = await create(client)
        draft = edited(initial)
        draft['rows'][0]['current_includes'] = ['心脏']
        draft['overrides']['11'] = {'1:1:1': {'current_includes': ['未映射应用']}}
        data = await save(client, initial, draft)
        route = f"/api/probes/workspaces/{data['id']}"
        results = (await client.get(route + '/results')).json()['results']
        by_model = {r['model_id']: r for r in results}
        assert by_model[10]['current_status'] == 'conditional'
        assert by_model[10]['current_includes'] == ['心脏']
        assert '未映射应用' in by_model[11]['current_reason']
        assert by_model[11]['current_status'] == 'pending'
        assert by_model[20]['current_excludes'] == ['心脏']
        assert by_model[20]['current_includes'] == []
        content = (await client.get(route + '/export')).content
        preview = await client.post(route + '/import-preview', files={'file': ('draft.xlsx', content)})
        assert preview.status_code == 200, preview.text
        restored = preview.json()['data']
        assert restored['rows'][0]['current_includes'] == ['心脏']
        assert restored['overrides']['11']['1:1:1']['current_includes'] == ['未映射应用']
    await engine.dispose()


def test_provenance_backed_legacy_conversion_is_narrow_and_idempotent():
    rule = {'current_status': 'conditional', 'current_excludes': ['神经', '乳腺'],
            'notes': '现状依据：V5现状!AB19 √(甲状腺)；发布说明 1.14.65 √(甲状腺)'}
    for changes in ({'notes': '√(甲状腺)'}, {'current_excludes': ['甲状腺']},
                    {'current_includes': []}, {'notes': '现状依据：V5现状!AB19 √(除神经)'}):
        other = {**rule, **changes}
        before = dict(other)
        workspace.restore_source_includes(other, ['甲状腺', '乳腺'])
        assert other == before
    workspace.restore_source_includes(rule, ['甲状腺', '乳腺'])
    workspace.restore_source_includes(rule, ['甲状腺', '乳腺'])
    assert rule['current_includes'] == ['甲状腺']
    assert rule['current_excludes'] == []
