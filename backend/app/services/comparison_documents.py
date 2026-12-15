"""Resolve descriptions from controlled originals for the configured model on each row."""
from collections import defaultdict
import hashlib
import re
import unicodedata
from urllib.parse import urlencode

from sqlalchemy import bindparam, text

from app.services.comparison_descriptions import description_matcher, item_codes
from app.services.comparison_hardware import load_hardware_scopes
from app.services.comparison_passages import reviewed_passage
from app.services.feature_release_versions import version_sort_key
from app.services.knowledge_feature_detail import _mentions_feature
from app.services.knowledge_runtime import series_market
from app.services.knowledge_sources import CitationSourceError, citation_evidence


def _model_key(label):
    # Preserve brand, suffix and edition. A different model may share the number.
    return ''.join(unicodedata.normalize('NFKC', label or '').casefold().split())


def _listed_models(label):
    parts = re.split(r'[/、,，]', label.strip())
    prefix = re.match(r'^(VINNO|ULTIMUS)\s*(?=\d)', parts[0], re.I)
    return {_model_key(prefix[1] + part if prefix and re.fullmatch(r'\s*\d+[A-Za-z]*\s*', part)
                       else part) for part in parts}


def _manual_declaration(content):
    body = unicodedata.normalize('NFKC', content)
    cover = re.search(r'(?:^|\n)型号\s*:\s*(.+?)(?=\n(?:版本|日期)|$)', body, re.S)
    if cover:
        return _listed_models(cover[1])
    intro = re.search(r'(?:简介\s*\n)((?:VINNO|ULTIMUS)\b.+?)(?:彩色超声诊断仪|\(以下简称本产品)', body, re.I | re.S)
    if intro:
        return _listed_models(re.sub(r'[, (]*(?:是数字化|数字化)?$', '', intro[1]))
    return set()


async def _sources(db, members, parents, *, by_edition=False, marketed_names=None):
    docs = (await db.execute(text("""SELECT d.id,d.title,d.file_name,d.product_series,d.document_type,
          d.market,d.version,d.sha256, e.document_id IS NOT NULL AS text_ready
        FROM knowledge_documents d
        LEFT JOIN knowledge_document_extractions e ON e.document_id=d.id AND e.status='completed'
          AND e.source_sha256=d.sha256
        WHERE d.source_status='active' AND LOWER(d.file_name) LIKE '%.pdf'
          AND ((e.document_id IS NOT NULL AND d.document_type IN ('whitepaper','manual')) OR :by_edition)
          ORDER BY d.id DESC"""), {'by_edition': by_edition})).mappings().all()
    declarations = defaultdict(set)
    covers = await db.execute(text("""SELECT c.document_id,c.content,c.content_hash
        FROM knowledge_document_chunks c JOIN knowledge_documents d ON d.id=c.document_id
        JOIN knowledge_document_extractions e ON e.document_id=d.id AND e.status='completed'
          AND e.source_sha256=d.sha256 WHERE d.source_status='active' AND d.document_type='manual'
          AND c.page_number BETWEEN 1 AND 12
          AND (c.content LIKE '%型号%' OR c.content LIKE '%以下简称本产品%')"""))
    for doc_id, content, digest in covers:
        if hashlib.sha256(content.encode()).hexdigest() == digest:
            declarations[doc_id].update(_manual_declaration(content))

    sources = []
    for doc in docs:
        scope = _listed_models(doc['product_series'] or '')
        if doc['document_type'] == 'manual':
            scope.update(declarations[doc['id']])
        market = doc['market']
        models = [m.name for m in members if _model_key(m.name) in scope and (
            not by_edition or market not in {'domestic', 'overseas'} or series_market(parents[m.series_id]) == market
        )]
        product_names = (marketed_names or {}).get(market, ())
        if not models and scope.intersection(_model_key(alias) for alias in product_names):
            models = [m.name for m in members if series_market(parents[m.series_id]) == market]
        if models:
            sources.append({**doc, 'models': models})
    # Stable ties retain descending registration id; prefer a recent, domestic original.
    sources.sort(key=lambda d: version_sort_key((d['version'] or '').lstrip('Rr')), reverse=True)
    sources.sort(key=lambda d: (d['document_type'] != 'whitepaper', d['market'] != 'domestic',
                                d['models'][0] != members[0].name))
    return sources


async def _approved_names(db):
    names = defaultdict(list)
    links = await db.execute(text("""SELECT DISTINCT i.ipn,n.name FROM feature_names n
        JOIN feature_config_item_links l ON l.feature_id=n.feature_id
        JOIN config_items i ON l.config_item_id=i.id
        WHERE n.review_status='approved' AND l.review_status='approved' AND l.relation_type='primary'
          AND length(trim(n.name)) >= 3 ORDER BY i.ipn,n.name"""))
    for ipn, name in links:
        if name.strip().casefold() not in {'auto', 'flow', 'mode', 'color', 'imaging'}:
            names['ipn:' + str(ipn)].append(name)
    return names


_BRANDED_MODEL = re.compile(r'(?:VINNO\s*[-\d]|ULTIMUS\s*[a-z0-9])', re.I)
_PAGE_SUBJECT = re.compile(r'(?:^|\n)(?:适用机型|机型|型号)\s*[:：]\s*([^\n]+)')


def _manual_page_models(chunks, models):
    # Some IFU pages contain individual-model tables in a shared manual.
    # Consider all chunks on the page, including a subject on an earlier chunk.
    pages = defaultdict(list)
    for chunk in chunks:
        pages[chunk['page_number']].append(chunk['content'])
    by_page = {}
    for page, parts in pages.items():
        body = '\n'.join(parts)
        if not _BRANDED_MODEL.search(body):
            by_page[page] = models
            continue
        subjects = _PAGE_SUBJECT.findall(body)
        if len(subjects) == 1 and not _BRANDED_MODEL.search(_PAGE_SUBJECT.sub('', body)):
            listed = _listed_models(subjects[0])
            by_page[page] = [m for m in models if _model_key(m) in listed]
        else:
            by_page[page] = []
    return by_page


async def attach_descriptions(db, rows, members, parents, origin, issues, *, snapshots=None, marketed_names=None):
    for row in rows:
        row['descriptionStatus'] = 'not_found'
    by_edition = snapshots is not None
    sources = await _sources(db, members, parents, by_edition=by_edition, marketed_names=marketed_names)
    documents = []
    if by_edition:
        seen = set()
        for doc in sources:
            key = (doc['sha256'], doc['market'], doc['version'])
            if key in seen:
                continue
            seen.add(key)
            documents.append({'title': doc['title'], 'models': list(dict.fromkeys(doc['models'])),
                              'market': doc['market'], 'version': doc['version'], 'type': doc['document_type'],
                              'text_ready': bool(doc['text_ready']),
                              'url': f"{origin}/api/knowledge/documents/{doc['id']}/preview?version_id={doc['sha256']}"})
        sources = [doc for doc in sources if doc['text_ready'] and doc['document_type'] in {'whitepaper', 'manual'}]
    if not sources or not rows:
        return documents
    chunks = defaultdict(list)
    query = text("""SELECT document_id,id,content,page_number FROM knowledge_document_chunks
        WHERE document_id IN :ids ORDER BY document_id,chunk_index""").bindparams(bindparam('ids', expanding=True))
    for chunk in (await db.execute(query, {'ids': [d['id'] for d in sources]})).mappings():
        chunks[chunk['document_id']].append(chunk)

    for doc in sources:
        doc['page_models'] = (_manual_page_models(chunks[doc['id']], doc['models'])
                              if doc['document_type'] == 'manual' else {})
    hardware = await load_hardware_scopes(db, members, parents, snapshots=snapshots)
    approved = await _approved_names(db)
    verified = {}
    pdf_pages = {}
    for row in rows:
        names = row['_source_names']
        category = row['_category']
        if category.casefold() == 'optional features':
            names = list(dict.fromkeys([*names, *approved[row['field']]]))
        codes = item_codes(names, category)
        ipn = row['field'].removeprefix('ipn:')
        row_models = {s['model'] for s in row['selections']}
        candidates = []
        locator_terms = [n for n in row['_source_names'] if len(n) >= 4]
        for order, doc in enumerate(sources):
            matchers = {}
            guide_conflicts = {}
            for name in doc['models']:
                if name in row_models and name not in matchers:
                    conflicts = hardware.ambiguous(name, doc['market'], doc['version'], row['field'], codes)
                    matchers[name] = description_matcher(names, category, ipn, conflicts)
                    # A same-name probe can span hardware generations even in a
                    # versioned paper. Pairing a guide requires the specific probe.
                    if category.casefold() == 'probes' and codes:
                        older = hardware.ambiguous(name, doc['market'], None, row['field'], codes)
                        if older:
                            guide_conflicts[name] = description_matcher(names, category, ipn, older)
            if not matchers:
                continue
            for chunk in chunks[doc['id']]:
                body = chunk['content']
                applicable = doc['page_models'].get(chunk['page_number'], doc['models'])
                model = next((m for m in applicable if m in matchers), None)
                if model is None:
                    continue
                match = matchers[model]
                description = reviewed_passage(model, row['field'], doc['sha256'], chunk['page_number'], body)
                if not description:
                    description = match(body, doc['document_type'])
                if description and model in guide_conflicts and '穿刺架' in description['excerpt']:
                    if not guide_conflicts[model](body, doc['document_type']):
                        row['descriptionStatus'] = 'unverified'
                        continue
                if description:
                    candidates.append((description.get('rank', 0), order, doc, chunk, model, description))
                elif (doc['document_type'] == 'whitepaper'
                      and _mentions_feature(body, locator_terms)):
                    # A mention is a usable locator but does not supply a description.
                    candidates.append((2, order, doc, chunk, model, {}))
        editions = set()
        for _, _, doc, chunk, model, description in sorted(candidates, key=lambda c: c[:2]):
            edition = (doc['sha256'], doc['market'], doc['version'])
            if edition in editions:
                continue
            key = (doc['id'], chunk['id'])
            if key not in verified:
                try:
                    verified[key] = await citation_evidence(db, doc['id'], doc['sha256'],
                                                           chunk_id=chunk['id'], pdf_pages=pdf_pages)
                except CitationSourceError as error:
                    verified[key] = None
                    issues.append(f"资料{doc['id']}原件核验未通过：{error}")
            evidence = verified[key]
            if evidence is None or evidence['text'] != chunk['content']:
                if description:
                    row['descriptionStatus'] = 'unverified'
                continue
            ref = evidence['source_ref']
            url = f"{origin}/api/knowledge/documents/{doc['id']}/evidence?" + urlencode({
                'version_id': doc['sha256'], 'chunk_id': chunk['id']})
            source_url = origin + evidence['preview_url']
            label = f"{doc['title']} · {ref}（说明资料{doc['version']}；配置版本见各机型）"
            detail = {'url': url, 'documentType': doc['document_type'],
                      'documentVersion': doc['version'], 'model': model,
                      'sourceRef': ref, 'page': evidence['page']}
            if description:
                detail.update(section=description['section'], excerpt=description['excerpt'])
            if by_edition:
                editions.add(edition)
                row.setdefault('documentEditions', []).append({
                    **detail, 'market': doc['market'], 'label': doc['title'], 'sourceUrl': source_url,
                })
                continue
            row['sourceUrl'] = source_url
            row['sourceVersion'] = doc['version']
            row['sourceLabel'] = label
            row['documentEvidence'] = detail
            if description:
                row['descriptionStatus'] = 'matched'
            break
    return documents
