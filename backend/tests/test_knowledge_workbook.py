from hashlib import sha256
from io import BytesIO
import sqlite3

from openpyxl import load_workbook
from pypdf import PdfWriter
import pytest

from test_knowledge_qa_api import TEST_QUERY_SCOPE, _client_for, _create_qa_database

ROOT = "/api/knowledge"
WORKBOOK = ROOT + "/questions/workbook"


def edit(data, cells):
    workbook = load_workbook(BytesIO(data))
    for sheet, coordinate, value in cells:
        workbook[sheet][coordinate] = value
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


@pytest.mark.asyncio
async def test_roundtrip_edits_published_answer_and_queues_new_questions(tmp_path):
    path = tmp_path / "qa.db"
    _create_qa_database(path)
    client, engine = await _client_for(path)
    question = "按钮如何调节亮度？"
    citations = [{"document_id": 1, "source_ref": "第2页", "excerpt": "亮度设置"}]
    try:
        async with client:
            asked = (await client.post(ROOT + "/questions/ask", json={"question": question, "scope": TEST_QUERY_SCOPE})).json()
            question_id = asked["question_id"]
            detail = f"{ROOT}/questions/{question_id}"
            response = await client.put(detail + "/answer", json={"answer_text": "从设置调整。",
                "alias_questions": ["怎样调亮度？"], "citations": citations, "change_note": "首次发布"})
            assert response.status_code == 200, response.text
            before = response.json()
            history = (await client.get(detail + "/history")).json()
            exported = await client.get(WORKBOOK, params={"status": "answered", "q": "调节", "all_scopes": True})
            assert exported.status_code == 200, exported.text
            workbook = load_workbook(BytesIO(exported.content))
            assert workbook["问答档案"]["A2"].value == question_id
            assert workbook["问答档案"].max_row == 2
            assert workbook["批量提问"]["F1"].value == "原文出处"
            changed = edit(exported.content, [
                ("问答档案", "B2", "如何调节亮度？"), ("问答档案", "C2", "从显示设置调整。"),
                ("批量提问", "A2", "国内某款如何导出报告？"), ("批量提问", "C2", "国内"),
                ("批量提问", "G2", "需要操作说明书"),
                ("批量提问", "A3", "未注明机型的问题如何处理？"), ("批量提问", "E3", "根据资料使用自定义预设。"),
            ])
            files = {"file": ("qa.xlsx", changed)}
            preview = await client.post(WORKBOOK + "/preview", files=files)
            assert preview.status_code == 200, preview.text
            report = preview.json()
            assert [row["status"] for row in report["rows"]] == ["update", "new", "new"]
            assert (await client.get(detail)).json()["draft"] is None
            result = await client.post(WORKBOOK + "/apply", files=files, data={"fingerprint": report["fingerprint"]})
            assert result.status_code == 200, result.text
            after = (await client.get(detail)).json()
            assert after["answer"] == before["answer"]
            assert after["draft"]["question_text"] == "如何调节亮度？"
            assert after["draft"]["answer_text"] == "从显示设置调整。"
            assert after["draft"]["alias_questions"] == before["alias_questions"]
            assert after["draft"]["citations"][0]["source_ref"] == "第2页"
            assert (await client.get(detail + "/history")).json()["items"][-1] == history["items"][-1]
            pending = (await client.get(ROOT + "/questions", params={"workflow": "unanswered", "all_scopes": True})).json()
            assert pending["total"] == 1
            assert pending["items"][0]["intake"]["scope"] == {"market": "domestic"}
            assert pending["items"][0]["intake"]["missing_material"] == "需要操作说明书"
            answered = (await client.get(ROOT + "/questions", params={"workflow": "draft", "all_scopes": True, "q": "自定义预设"})).json()
            assert answered["items"][0]["scope"] is None and answered["items"][0]["draft"]["answer_text"]
            stale = await client.post(WORKBOOK + "/apply", files=files, data={"fingerprint": report["fingerprint"]})
            assert stale.status_code == 409
            with sqlite3.connect(path) as db:
                assert db.execute("SELECT count(*) FROM knowledge_questions").fetchone()[0] == 3
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_preview_revalidates_concurrent_revisions_and_leaves_other_rows_untouched(tmp_path):
    path = tmp_path / "qa.db"
    _create_qa_database(path)
    client, engine = await _client_for(path)
    try:
        async with client:
            for question in ("亮度如何调整？", "怎样导出检查报告？"):
                asked = await client.post(ROOT + "/questions/ask", json={"question": question, "scope": TEST_QUERY_SCOPE})
                result = await client.put(f'{ROOT}/questions/{asked.json()["question_id"]}/answer',
                                          json={"answer_text": "正式答案", "change_note": "首次发布"})
                assert result.status_code == 200, result.text
            exported = await client.get(WORKBOOK, params={"status": "answered", "all_scopes": True})
            files = {"file": ("qa.xlsx", edit(exported.content, [
                ("问答档案", "C2", "拟修订甲"), ("问答档案", "C3", "拟修订乙"),
            ]))}
            report = (await client.post(WORKBOOK + "/preview", files=files)).json()
            assert report["counts"]["update"] == 2, report
            first, second = [f'{ROOT}/questions/{row["question_id"]}' for row in report["rows"]]
            concurrent = await client.put(first + "/draft-answer", json={"answer_text": "系统内刚保存的草稿",
                "expected_version": 1, "expected_draft_revision": 0, "change_note": "系统内修订"})
            assert concurrent.status_code == 200, concurrent.text
            result = await client.post(WORKBOOK + "/apply", files=files, data={"fingerprint": report["fingerprint"]})
            assert result.status_code == 409, result.text
            assert (await client.get(first)).json()["draft"]["answer_text"] == "系统内刚保存的草稿"
            assert (await client.get(second)).json()["draft"] is None
            current = await client.get(WORKBOOK, params={"status": "answered", "all_scopes": True})
            sheet = load_workbook(BytesIO(current.content))["问答档案"]
            assert [sheet[f'C{row}'].value for row in (2, 3)] == ["正式答案", "正式答案"]
            edited = edit(current.content, [("问答档案", "C2", "改正式答案")])
            conflict = (await client.post(WORKBOOK + "/preview", files={"file": ("qa.xlsx", edited)})).json()
            assert conflict["rows"][0]["status"] == "conflict"
            assert "待确认" in conflict["rows"][0]["message"]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_export_pages_and_batch_intake_validates_original(tmp_path):
    path = tmp_path / "qa.db"
    pdf = tmp_path / "original.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(pdf)
    digest = sha256(pdf.read_bytes()).hexdigest()
    excerpt = "Import settings"
    _create_qa_database(path)
    client, engine = await _client_for(path)
    try:
        with sqlite3.connect(path) as db:
            db.execute("UPDATE knowledge_documents SET file_path=?,sha256=? WHERE id=1", (str(pdf), digest))
            db.execute("""INSERT INTO knowledge_document_extractions
               (document_id,extractor_version,source_sha256,status,chunk_count) VALUES(1,'test',?,'completed',1)""", (digest,))
            db.execute("""INSERT INTO knowledge_document_chunks
                (document_id,chunk_index,page_number,source_ref,content,normalized_content,content_hash)
                VALUES (1,0,1,'第1页',?,?,?)""", (excerpt, excerpt, sha256(excerpt.encode()).hexdigest()))
        async with client:
            asked = await client.post(ROOT + "/questions/ask", json={"question": "匹配条目0", "scope": TEST_QUERY_SCOPE})
            overseas = dict(TEST_QUERY_SCOPE, country=None, market="overseas", product_model_id=903)
            await client.post(ROOT + "/questions/ask", json={"question": "匹配条目海外", "scope": overseas})
            with sqlite3.connect(path) as db:
                key = db.execute("SELECT scope_key FROM knowledge_questions WHERE id=?", (asked.json()["question_id"],)).fetchone()[0]
                db.executemany("INSERT INTO knowledge_questions(question_text,normalized_question,scope_key) VALUES(?,?,?)",
                               [(f"匹配条目{i}", f"匹配条目{i}", key) for i in range(1, 205)] + [("无关条目", "无关条目", key)])
            exported = await client.get(WORKBOOK, params={"workflow": "unanswered", "q": "匹配条目", **TEST_QUERY_SCOPE})
            assert exported.status_code == 200, exported.text
            assert load_workbook(BytesIO(exported.content))["问答档案"].max_row == 206
            empty = await client.get(WORKBOOK, params={"workflow": "draft", **TEST_QUERY_SCOPE})
            cells = [("批量提问", "A2", "如何导入预设？"), ("批量提问", "B2", 901),
                     ("批量提问", "D2", "1.14.80"), ("批量提问", "E2", "使用设置菜单。")]
            async def preview_page(page):
                data = edit(empty.content, [*cells, ("批量提问", "F2", f"资料 1 | 1.14.80 | 第 {page} 页 | {digest}")])
                files = {"file": ("qa.xlsx", data)}
                return files, (await client.post(WORKBOOK + "/preview", files=files)).json()

            _, bad = await preview_page(2)
            assert bad["rows"][0]["status"] == "conflict"
            files, good = await preview_page(1)
            assert good["counts"]["new"] == 1, good
            result = await client.post(WORKBOOK + "/apply", files=files, data={"fingerprint": good["fingerprint"]})
            assert result.status_code == 200, result.text
            neutral_scope = {key: value for key, value in TEST_QUERY_SCOPE.items() if key != "country"}
            listed = await client.get(ROOT + "/questions", params={"workflow": "draft", **neutral_scope})
            record = listed.json()["items"][0]
            assert record["draft"]["source_versions"][0]["sha256"] == digest
            assert record["draft"]["citations"][0]["source_ref"] == "PDF第1页"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_workbook_preview_rejects_duplicate_rows_formula_and_scope_edits(tmp_path):
    path = tmp_path / "qa.db"
    _create_qa_database(path)
    client, engine = await _client_for(path)
    try:
        async with client:
            saved = await client.post(ROOT + "/questions/draft", json={"question_text": "请问如何导出报告？",
                "answer_text": "=所见原文", "expected_version": 0, "change_note": "初稿", "scope": TEST_QUERY_SCOPE})
            assert saved.status_code == 200, saved.text
            result = await client.get(WORKBOOK, params={"workflow": "draft", "all_scopes": True})
            assert result.status_code == 200
            sheet = load_workbook(BytesIO(result.content))["问答档案"]
            assert sheet["C2"].data_type == "s"
            unchanged = (await client.post(WORKBOOK + "/preview", files={"file": ("qa.xlsx", result.content)})).json()
            assert unchanged["rows"][0]["status"] == "unchanged"
            changed = edit(result.content, [("问答档案","H2","1.14.81"),
                ("批量提问","A2","同一问题？"),("批量提问","A3","同一问题？"),("批量提问","A4","=1+1")])
            report = (await client.post(WORKBOOK + "/preview", files={"file": ("qa.xlsx", changed)})).json()
            assert [row["status"] for row in report["rows"]] == ["conflict","conflict","conflict","invalid"]
            assert not report["can_apply"]
    finally:
        await engine.dispose()
