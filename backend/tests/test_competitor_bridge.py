"""Read-only series comparison uses frozen evidence, never live configuration."""
import json
import pytest
from sqlalchemy import text
from test_knowledge_parameters import client_for

@pytest.mark.asyncio
async def test_series_union_keeps_optional_and_domestic_provenance(tmp_path, monkeypatch):
    from app.services.competitor_bridge import series_comparison
    async with client_for(tmp_path) as (_, factory):
        async with factory() as db:
            await db.execute(text("UPDATE product_models SET name='VINNO 10' WHERE id IN (1,3)"))
            await db.execute(text("UPDATE product_models SET name='VINNO 9' WHERE id=2"))
            source = {'models':[{'id':1,'name':'VINNO 10'},{'id':2,'name':'VINNO 9'}], 'items':[
                {'id':10,'ipn':'1000101','zh_desc':'功能甲','values':{'1':{'selection_config':'X'},'2':{'selection_config':'O'}}},
                {'id':11,'ipn':'1000102','zh_desc':'仅其他产品','values':{'2':{'selection_config':'X'}}}]}
            await db.execute(text('UPDATE config_versions SET snapshot_data=:s WHERE id=1'),{'s':json.dumps(source)})
            overseas={'models':[{'id':3,'name':'VINNO 10'}],'items':[
                {'id':10,'ipn':'1000101','zh_desc':'功能甲','values':{'3':{'selection_config':'O'}}},
                {'id':12,'ipn':'1000103','zh_desc':'海外独有','values':{'3':{'selection_config':'O'}}},
                {'id':13,'ipn':'1000104','zh_desc':'禁止','values':{'3':{'selection_config':'#','current_config':'X'}}}]}
            await db.execute(text("INSERT INTO config_versions(id,series_id,version_number,snapshot_data) VALUES (2,2,'1.14.80',:s)"),{'s':json.dumps(overseas)})
            await db.commit()
            monkeypatch.setattr('app.services.competitor_bridge.read_subseries',lambda m,p:({1:['V10系-国内'],2:['V10系-国内'],3:['V10系-海外CE']},[]))
            before=(await db.execute(text('SELECT snapshot_data FROM config_versions ORDER BY id'))).scalars().all()
            result=await series_comparison(db,'VINNO 10','http://localhost:3006')
            assert result['series']=='VINNO 10'
            rows={r['field']:r for r in result['rows']}
            assert set(rows)=={'ipn:1000101','ipn:1000103'}
            assert rows['ipn:1000101']['value']=='标配 / 选配'
            assert [s['selection'] for s in rows['ipn:1000101']['selections']]==['X','O']
            assert rows['ipn:1000103']['value']=='选配'
            assert 'current_config' not in json.dumps(result)
            assert (await db.execute(text('SELECT snapshot_data FROM config_versions ORDER BY id'))).scalars().all()==before

@pytest.mark.asyncio
async def test_unknown_identity_does_not_fall_back_to_prefix(tmp_path):
    from app.services.competitor_bridge import series_comparison, BridgeNotFound
    async with client_for(tmp_path) as (_,factory):
        async with factory() as db:
            with pytest.raises(BridgeNotFound):await series_comparison(db,'VINNO 60','http://localhost:3006')
