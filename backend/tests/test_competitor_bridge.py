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
                {'id':10,'ipn':'1000101','zh_desc':'功能甲','en_desc':'Feature A','values':{'1':{'selection_config':'X'},'2':{'selection_config':'O'}}},
                {'id':11,'ipn':'1000102','zh_desc':'仅其他产品','values':{'2':{'selection_config':'X'}}}]}
            await db.execute(text('UPDATE config_versions SET snapshot_data=:s WHERE id=1'),{'s':json.dumps(source)})
            overseas={'models':[{'id':3,'name':'VINNO 10'}],'items':[
                {'id':10,'ipn':'1000101','zh_desc':'功能甲','values':{'3':{'selection_config':'O'}}},
                {'id':12,'ipn':'1000103','zh_desc':'海外独有','values':{'3':{'selection_config':'O'}}},
                {'id':13,'ipn':'1000104','zh_desc':'禁止','values':{'3':{'selection_config':'#','current_config':'X'}}}]}
            await db.execute(text("INSERT INTO config_versions(id,series_id,version_number,snapshot_data) VALUES (2,2,'1.14.80',:s)"),{'s':json.dumps(overseas)})
            await db.commit()
            monkeypatch.setattr('app.services.competitor_bridge.get_subseries_editor',lambda m,p:{'groups':[
                {'name':'V10系-国内','model_ids':[1,2],'missing_models':[]},
                {'name':'V10系-海外CE','model_ids':[3],'missing_models':[]},
                {'name':'其他分组','model_ids':[],'missing_models':['不相关旧机型']}]})
            before=(await db.execute(text('SELECT snapshot_data FROM config_versions ORDER BY id'))).scalars().all()
            result=await series_comparison(db,'VINNO 10','http://localhost:3006')
            assert result['series']=='VINNO 10'
            rows={r['field']:r for r in result['rows']}
            assert set(rows)=={'ipn:1000101','ipn:1000103'}
            assert rows['ipn:1000101']['value']=='标配 / 选配'
            assert rows['ipn:1000101']['nameZh'] == ['功能甲']
            assert rows['ipn:1000101']['nameEn'] == ['Feature A']
            assert 'VINNO 10' in rows['ipn:1000101']['configuration']
            assert rows['ipn:1000101']['selection']=='标配 / 选配'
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

@pytest.mark.asyncio
@pytest.mark.parametrize('corrupt', [False, True])
async def test_real_original_is_verified_or_rejected_without_losing_configuration(tmp_path, corrupt):
    import hashlib
    from reportlab.pdfgen.canvas import Canvas
    from app.models.knowledge import KnowledgeDocument, KnowledgeDocumentExtraction, KnowledgeDocumentChunk
    from app.services.competitor_bridge import series_comparison
    content = ('5.1 Other Feature\n• Mentions Feature Alpha in passing.\n'
               '5.2 Feature Alpha\n• Captures spectral envelopes\n  and measures automatically.\n'
               '5.3 Adjacent Feature\n• Adjacent details only.')
    path = tmp_path / 'manual.pdf'
    canvas = Canvas(str(path))
    for index, line in enumerate(content.splitlines()):
        canvas.drawString(20, 700 - index * 15, line)
    canvas.save()
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    async with client_for(tmp_path) as (_,factory):
        async with factory() as db:
            raw=json.loads((await db.execute(text('SELECT snapshot_data FROM config_versions WHERE id=1'))).scalar_one())
            raw['items'][0]['zh_desc']='中文功能名'
            raw['items'][0]['en_desc']='Feature Alpha'
            raw['items'][0]['category']='Optional Features'
            raw['items'][1].update(category='Probes', en_desc='Feature Alpha')
            await db.execute(text('UPDATE config_versions SET snapshot_data=:s WHERE id=1'),{'s':json.dumps(raw)})
            db.add(KnowledgeDocument(id=1,document_type='whitepaper',title='Old manual',file_name='manual.pdf',file_path=str(path),sha256=sha,source_status='active',product_series='VINNO 6',market='domestic',version='1.14.70'))
            await db.flush()
            db.add(KnowledgeDocumentExtraction(document_id=1,status='completed',source_sha256=sha,extractor_version='test'))
            db.add(KnowledgeDocumentChunk(document_id=1,chunk_index=0,page_number=1,source_ref='Page 1',content=content,normalized_content='featurealpha',content_hash=hashlib.sha256(content.encode()).hexdigest()))
            await db.commit()
            if corrupt:path.write_bytes(b'changed original')
            result=await series_comparison(db,'VINNO 6','http://localhost:3006')
            row=next(r for r in result['rows'] if r['field']=='ipn:1000101')
            if corrupt:
                assert '/configuration/' in row['sourceUrl']
                assert result['issues'] and 'documentEvidence' not in row
            else:
                assert row['sourceUrl'].endswith(sha+'#page=1')
                assert row['documentEvidence']['documentVersion']=='1.14.70'
                assert row['sourceVersion']=='1.14.70'
                assert row['selections'][0]['version']=='1.14.80-正式版'
                assert row['documentEvidence']['excerpt'] == 'Captures spectral envelopes and measures automatically.'
                assert row['documentEvidence']['section'] == '5.2 Feature Alpha'
                probe = next(r for r in result['rows'] if r['field'] == 'ipn:1000102')
                assert 'excerpt' not in probe['documentEvidence']

@pytest.mark.asyncio
async def test_latest_snapshot_only_and_html_source_escapes_original(tmp_path):
    import httpx
    from fastapi import FastAPI
    from app.database import get_db
    from app.api.competitor_bridge import router
    async with client_for(tmp_path) as (_,factory):
        async with factory() as db:
            raw=json.loads((await db.execute(text('SELECT snapshot_data FROM config_versions WHERE id=1'))).scalar_one())
            raw['items'][0]['zh_desc']='<script>alert(1)</script>'
            raw['items'][0]['values']['1']['selection_config']='#'
            await db.execute(text("INSERT INTO config_versions(id,series_id,version_number,snapshot_data) VALUES (2,1,'1.14.81',:s)"),{'s':json.dumps(raw)})
            await db.commit()
        app=FastAPI();app.include_router(router,prefix='/api/competitor-bridge')
        async def database():
            async with factory() as db:yield db
        app.dependency_overrides[get_db]=database
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            result=await client.get('/api/competitor-bridge/series',params={'name':'VINNO 6'})
            assert result.status_code==200
            assert not any(r['field']=='ipn:1000101' for r in result.json()['rows'])
            page=await client.get('/api/competitor-bridge/configuration/2',params={'model_id':1,'field':'ipn:1000101'})
            assert page.status_code==200 and '&lt;script&gt;' in page.text and '<script>' not in page.text
            assert page.headers['cache-control']=='no-store'
            assert (await client.post('/api/competitor-bridge/series')).status_code==405
            assert (await client.get('/api/competitor-bridge/series',params={'name':'unknown'})).status_code==404
            assert (await client.get('/api/competitor-bridge/configuration/2',params={'model_id':3,'field':'ipn:1000101'})).status_code==404


@pytest.mark.asyncio
async def test_shared_manual_scope_follows_row_model_and_exportable_original(tmp_path):
    import hashlib
    from reportlab.pdfgen.canvas import Canvas
    from app.models.knowledge import KnowledgeDocument, KnowledgeDocumentExtraction, KnowledgeDocumentChunk
    from app.services.competitor_bridge import series_comparison

    async with client_for(tmp_path) as (_, factory):
        async with factory() as db:
            raw = json.loads(await db.scalar(text('SELECT snapshot_data FROM config_versions WHERE id=1')))
            raw['items'][0].update(zh_desc='穿刺增强', category='Optional Features')
            await db.execute(text('UPDATE config_versions SET snapshot_data=:s WHERE id=1'), {'s':json.dumps(raw)})
            pages = ['型号:VINNO 5、VINNO 6\n版本:R2',
                     '机型:VINNO 5\n穿刺增强通过其他型号的处理流程显示影像。',
                     '穿刺增强通过光束偏转技术提高显示效果。']
            path = tmp_path / 'shared.pdf'
            canvas = Canvas(str(path))
            for _ in pages:
                canvas.drawString(20, 700, 'fixture')
                canvas.showPage()
            canvas.save()
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            db.add(KnowledgeDocument(id=8, document_type='manual', title='基本用户手册',
                                     product_series='V family', file_name='shared.pdf', file_path=str(path),
                                     source_status='active', sha256=sha, market='domestic', version='R2'))
            await db.flush()
            db.add(KnowledgeDocumentExtraction(document_id=8,status='completed',source_sha256=sha,extractor_version='test'))
            for i, content in enumerate(pages):
                db.add(KnowledgeDocumentChunk(document_id=8,chunk_index=i,page_number=i+1,
                                              content=content,normalized_content=content,source_ref=f'Page {i+1}',
                                              content_hash=hashlib.sha256(content.encode()).hexdigest()))
            await db.commit()
            async def item(name):
                result = await series_comparison(db, name, 'http://localhost:3006')
                return next(row for row in result['rows'] if row['field']=='ipn:1000101')
            matched = await item('VINNO 6')
            assert matched['descriptionStatus'] == 'matched'
            assert matched['documentEvidence']['model'] == 'VINNO 6'
            assert matched['documentEvidence']['documentType'] == 'manual'
            assert matched['sourceUrl'].endswith('#page=3')
            assert matched['documentEvidence']['excerpt'] == pages[2]
            other = await item('VINNO 6EXP')
            assert other['descriptionStatus'] == 'not_found' and 'documentEvidence' not in other
            path.write_bytes(b'changed')
            failed = await item('VINNO 6')
            assert failed['descriptionStatus'] == 'unverified' and '/configuration/' in failed['sourceUrl']


@pytest.mark.asyncio
async def test_shared_subseries_keeps_available_members_and_explicit_variations(tmp_path, monkeypatch):
    from app.services.competitor_bridge import BridgeNotFound, series_comparison

    monkeypatch.setattr('app.services.competitor_bridge.get_subseries_editor', lambda *_: {'groups': [
        {'name': '国内产品族', 'model_ids': [1, 2, 3], 'missing_models': ['待登记型号']},
        {'name': '单一子系列', 'model_ids': [1], 'missing_models': []},
    ]})
    async with client_for(tmp_path) as (_, factory):
        async with factory() as db:
            result = await series_comparison(db, '国内产品族', 'http://localhost:3006', subseries=True)
            scope = result['configurationScope']
            assert [row['model'] for row in scope['included']] == ['VINNO 6', 'VINNO 6EXP']
            assert {row['model'] for row in scope['excluded']} == {'Other', '待登记型号'}
            rows = {row['field']: row for row in result['rows']}
            assert rows['ipn:1000101']['value'] == '随型号而异'
            assert rows['ipn:1000102']['value'] == '随型号而异'
            assert [selection['selection'] for selection in rows['ipn:1000102']['selections']] == ['O', '#']
            assert all('/configuration/' in item['sourceUrl'] for item in rows['ipn:1000102']['selections'])
            single = await series_comparison(db, '单一子系列', 'http://localhost:3006', subseries=True)
            assert single['rows'][0]['value'] == '标配'
            with pytest.raises(BridgeNotFound):
                await series_comparison(db, 'VINNO 6', 'http://localhost:3006', subseries=True)


@pytest.mark.asyncio
async def test_representative_model_combines_approved_aliases_and_frozen_editions(tmp_path, monkeypatch):
    from app.services.competitor_bridge import series_comparison

    async with client_for(tmp_path) as (_, factory):
        async with factory() as db:
            await db.execute(text("UPDATE product_models SET name='ULTIMUS 9E Super 科研版（URM）' WHERE id=1"))
            await db.execute(text("UPDATE product_models SET name='ULTIMUS 9' WHERE id IN (2,3)"))
            await db.execute(text("UPDATE product_series SET name='Tulip-Oversea' WHERE id=2"))
            raw = json.loads(await db.scalar(text('SELECT snapshot_data FROM config_versions WHERE id=1')))
            raw['models'][0]['name'] = 'ULTIMUS 9E Super 科研版（URM）'
            raw['models'][1]['name'] = 'ULTIMUS 9'
            await db.execute(text('UPDATE config_versions SET snapshot_data=:snapshot WHERE id=1'),
                             {'snapshot': json.dumps(raw)})
            raw['items'][0]['values']['1']['selection_config'] = '#'
            await db.execute(text("INSERT INTO config_versions(id,series_id,version_number,snapshot_data)"
                                  " VALUES (2,1,'1.14.81',:snapshot)"), {'snapshot': json.dumps(raw)})
            overseas = {**raw, 'models': [{'id': 3, 'name': 'ULTIMUS 9'}]}
            for item in overseas['items']:
                if '1' in item['values']:
                    item['values'] = {'3': {**item['values']['1'], 'selection_config': 'X'}}
            await db.execute(text("INSERT INTO config_versions(id,series_id,version_number,snapshot_data)"
                                  " VALUES (3,2,'1.14.82',:snapshot)"), {'snapshot': json.dumps(overseas)})
            result = await series_comparison(db, 'ULTIMUS 9', 'http://localhost:3006', representative=True)
            assert result['series'] == 'ULTIMUS 9E Super'
            assert {model['id'] for model in result['models']} == {1, 3}
            matches = next(row for row in result['rows'] if row['field'] == 'ipn:1000101')
            assert matches['value'] == '随市场、配置或版次而异'
            assert {(item['modelId'], item['market'], item['versionId']) for item in matches['selections']} == {
                (1, 'domestic', 1), (1, 'domestic', 2), (3, 'overseas', 3),
            }

            def unexpected_snapshots(*args):
                pytest.fail('document scope must not build configuration snapshots')

            monkeypatch.setattr('app.services.competitor_bridge._comparison_snapshots', unexpected_snapshots)
            scope = await series_comparison(db, 'ULTIMUS 9', 'http://localhost:3006',
                                            representative=True, documents_only=True)
            for key in ('series', 'models', 'documentScope'):
                assert scope[key] == result[key]
            assert scope['rows'] == []
            assert scope['configurationScope'] == {'included': [], 'excluded': []}
