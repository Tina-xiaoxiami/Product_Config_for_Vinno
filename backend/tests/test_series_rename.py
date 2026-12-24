import json
import pytest
from app.services.whitepaper_subseries import rename_series_references


def test_shared_rename_and_rollback(tmp_path, monkeypatch):
    path = tmp_path / 'subseries.json'
    monkeypatch.setenv('WHITEPAPER_SUBSERIES_FILE', str(path))
    data = {'sub_series': [
        {'name': 'old', 'series': 'old', 'models': ['old']},
        {'name': 'b', 'series_names': ['old', 'other'], 'models': ['one'],
         'model_refs': [{'name': 'one', 'series': 'old'}]}
    ]}
    path.write_text(json.dumps(data))
    with pytest.raises(RuntimeError):
        with rename_series_references('old', 'new'):
            groups = json.loads(path.read_text())['sub_series']
            assert groups[0] == {'name': 'old', 'series': 'new', 'models': ['old']}
            assert groups[1]['series_names'] == ['new', 'other']
            assert groups[1]['model_refs'][0]['series'] == 'new'
            raise RuntimeError('commit failed')
    assert json.loads(path.read_text()) == data
