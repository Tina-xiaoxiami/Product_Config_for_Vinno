import pytest

from test_probe_workspace import harness


@pytest.mark.asyncio
async def test_results_are_scoped_and_list_is_lightweight(tmp_path, monkeypatch):
    client, _, engine, _ = await harness(tmp_path, monkeypatch)
    url = '/api/probes/workspaces'
    async with client:
        made = await client.post(url, json={'name': 'Model scope', 'groups': ['V10']})
        assert made.status_code == 200, made.text
        wid = made.json()['id']
        summary = (await client.get(url, params={'summary': True})).json()
        assert summary == [{'id': wid, 'name': 'Model scope', 'revision': 1, 'has_draft': True}]
        full = (await client.get(f'{url}/{wid}/results')).json()
        single = (await client.get(f'{url}/{wid}/results', params={'model_id': 10})).json()
        assert single['results'] == [r for r in full['results'] if r['model_id'] == 10]
        assert single['results'] and full['diff'] == single['diff']
        assert (await client.get(f'{url}/{wid}/results?model_id=20')).status_code == 422
    await engine.dispose()
