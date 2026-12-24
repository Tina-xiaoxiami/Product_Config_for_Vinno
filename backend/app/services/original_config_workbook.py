"""Update a configuration workbook in its original Office package."""

import io
import posixpath
import re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from xml.dom import minidom
from zipfile import ZipFile

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, MergedCell
from openpyxl.utils.cell import column_index_from_string, get_column_letter, range_boundaries
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ConfigDraft, ConfigItem, ConfigValue, DraftBatch, ProductSeries
from app.services.config_workbook import (
    METADATA_SHEET,
    load_config_workbook,
    parse_config_rows,
    parse_workbook_structure,
)
from app.services.knowledge_content import validate_office_package
from app.services.model_identity import resolve_import_model_readonly

_SHEET_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_SHARED_STRINGS = "xl/sharedStrings.xml"
_NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?", re.ASCII)


async def export_original_workbook(
    db: AsyncSession, content: bytes, filename: str, model_ids: set[int],
) -> tuple[bytes, int, set[int]] | None:
    """Return workbook, unmatched row count and matched IDs, or None for no selected columns."""
    validate_office_package(content, ".xlsx")
    workbook = load_config_workbook(content, filename)
    if METADATA_SHEET in workbook.sheetnames:
        raise ValueError("请选择原始导入工作簿")
    sheet = workbook.active
    if sheet is None:
        raise ValueError("原工作簿没有活动工作表")

    structure = parse_workbook_structure(sheet, fallback_name=posixpath.splitext(filename)[0])
    series_names = [series.name for series, _ in structure]
    series_ids = dict((await db.execute(
        select(ProductSeries.name, ProductSeries.id).where(ProductSeries.name.in_(series_names))
    )).all())
    model_columns = {}
    removed_columns = set()
    for series, columns in structure:
        series_id = series_ids.get(series.name)
        for column in columns:
            model = await resolve_import_model_readonly(db, series_id, column.raw_header) if series_id else None
            if model is None or model.id not in model_ids:
                removed_columns.update(range(column.start, column.end + 1))
                continue
            if model.id in model_columns:
                raise ValueError(f"原工作簿机型「{model.name}」出现多次")
            model_columns[model.id] = column.field_columns
    if not model_columns:
        return None

    parsed_rows = parse_config_rows(sheet)
    rows = await _match_rows(db, parsed_rows)
    if not rows:
        raise ValueError("原工作簿没有可与系统匹配的配置项")
    item_ids = sorted({item_id for row_ids in rows.values() for item_id in row_ids})
    values = {
        (value.item_id, value.model_id): value
        for value in (await db.scalars(select(ConfigValue).where(
            ConfigValue.model_id.in_(model_columns), ConfigValue.item_id.in_(item_ids)
        ))).all()
    }
    deleted_pairs = set((await db.execute(
        select(ConfigDraft.item_id, ConfigDraft.model_id)
        .join(DraftBatch, ConfigDraft.batch_id == DraftBatch.id)
        .where(
            ConfigDraft.model_id.in_(model_columns),
            ConfigDraft.item_id.in_(item_ids),
            ConfigDraft.change_type == "delete",
            DraftBatch.status == "draft",
        )
    )).all())

    updates = defaultdict(dict)
    for row_number, row_ids in rows.items():
        for model_id, fields in model_columns.items():
            per_pair = set()
            for item_id in row_ids:
                pair = (item_id, model_id)
                value = values.get(pair)
                if pair in deleted_pairs:
                    per_pair.add(tuple(None for _ in fields))
                elif value is not None:
                    per_pair.add(tuple(getattr(value, field) for field in fields))
            if len(per_pair) > 1:
                raise ValueError(f"原工作簿第 {row_number} 行在同一机型下有多条不同配置")
            current = next(iter(per_pair), tuple(None for _ in fields))
            for column, value in zip(fields.values(), current):
                original = sheet.cell(row_number, column)
                if isinstance(original, MergedCell) or original.data_type == "f":
                    continue
                existing = "" if original.value is None else str(original.value).strip()
                if existing == (value or "").strip():
                    continue
                if value is not None and ILLEGAL_CHARACTERS_RE.search(value):
                    raise ValueError(f"配置单元格 {original.coordinate} 含有 Excel 不支持的字符")
                updates[row_number][column] = (value, original.data_type if original.value is not None else None)
    output = _patch_workbook(content, sheet.title, updates, removed_columns)
    return output, len(parsed_rows) - len(rows), set(model_columns)


def _row_key(ipn, category, row, name, v_code):
    if ipn and ipn.strip():
        return ("ipn", ipn.strip())
    return ("row", category, row, name, v_code)


async def _match_rows(db, parsed_rows):
    items_by_key = defaultdict(list)
    for item in await db.scalars(select(ConfigItem)):
        key = _row_key(item.ipn, item.category, item.row_index, item.rd_name, item.v_code)
        items_by_key[key].append(item.id)
    matches = {}
    for row in parsed_rows:
        key = _row_key(row["ipn"], row["category"], row["row_idx"], row["rd_name"], row["v_code"])
        items = items_by_key.get(key, [])
        if items:
            matches[row["row_idx"]] = items
    return matches


def _sheet_path(archive, title):
    workbook = minidom.parseString(archive.read("xl/workbook.xml"))
    relationships = minidom.parseString(archive.read("xl/_rels/workbook.xml.rels"))
    for sheet in workbook.getElementsByTagNameNS(_SHEET_NS, "sheet"):
        if sheet.getAttribute("name") == title:
            relation_id = sheet.getAttributeNS(_REL_NS, "id")
            for relation in relationships.getElementsByTagNameNS("*", "Relationship"):
                if relation.getAttribute("Id") == relation_id and relation.getAttribute("Type").endswith("/worksheet"):
                    path = relation.getAttribute("Target")
                    return path.lstrip("/") if path.startswith("/") else posixpath.normpath(posixpath.join("xl", path))
    raise ValueError("无法定位原工作簿的配置工作表")


def _new_sheet_node(parent, tag):
    qualified_name = f"{parent.prefix}:{tag}" if parent.prefix else tag
    return parent.ownerDocument.createElementNS(_SHEET_NS, qualified_name)


def _set_cell_value(cell, value, original_type, strings):
    for child in list(cell.childNodes):
        if child.namespaceURI == _SHEET_NS and child.localName in ("v", "is"):
            cell.removeChild(child)
    if cell.hasAttribute("t"):
        cell.removeAttribute("t")
    if not value:
        return

    if original_type == "n" and _NUMBER.fullmatch(value):
        cell.setAttribute("t", "n")
        node = text = _new_sheet_node(cell, "v")
    elif original_type == "b" and value in ("True", "False"):
        cell.setAttribute("t", "b")
        value = "1" if value == "True" else "0"
        node = text = _new_sheet_node(cell, "v")
    elif strings is not None:
        cell.setAttribute("t", "s")
        value = str(strings.index(value))
        node = text = _new_sheet_node(cell, "v")
    else:
        cell.setAttribute("t", "inlineStr")
        node = _new_sheet_node(cell, "is")
        text = _new_sheet_node(cell, "t")
        if value != value.strip():
            text.setAttributeNS("http://www.w3.org/XML/1998/namespace", "xml:space", "preserve")
        node.appendChild(text)
    text.appendChild(cell.ownerDocument.createTextNode(value))
    cell.insertBefore(node, cell.firstChild)


class _SharedStrings:
    def __init__(self, data):
        self.document = minidom.parseString(data)
        self.root = self.document.documentElement
        entries = self.root.getElementsByTagNameNS(_SHEET_NS, "si")
        self.count = len(entries)
        self.strings = {}
        for index, entry in enumerate(entries):
            nodes = [node for node in entry.childNodes if node.nodeType == node.ELEMENT_NODE]
            if len(nodes) == 1 and nodes[0].localName == "t":
                value = "".join(node.data for node in nodes[0].childNodes if node.nodeType == node.TEXT_NODE)
                self.strings.setdefault(value, index)
        self.changed = False

    def index(self, value):
        if value not in self.strings:
            entry = _new_sheet_node(self.root, "si")
            text = _new_sheet_node(entry, "t")
            text.setAttributeNS("http://www.w3.org/XML/1998/namespace", "xml:space", "preserve")
            text.appendChild(self.document.createTextNode(value))
            entry.appendChild(text)
            self.root.appendChild(entry)
            self.strings[value] = self.count
            self.count += 1
            self.changed = True
        return self.strings[value]

    def data(self, source, delta):
        if delta and self.root.hasAttribute("count"):
            self.root.setAttribute("count", str(int(self.root.getAttribute("count")) + delta))
            self.changed = True
        if self.changed and self.root.hasAttribute("uniqueCount"):
            self.root.setAttribute("uniqueCount", str(self.count))
        return self.document.toxml(encoding="utf-8") if self.changed else source


def _shared_references(sheet_data):
    return sum(cell.getAttribute("t") == "s" for cell in sheet_data.getElementsByTagNameNS(_SHEET_NS, "c"))


def _patch_sheet(xml, updates, removed_columns, strings):
    document = minidom.parseString(xml)
    sheet_data = document.getElementsByTagNameNS(_SHEET_NS, "sheetData")[0]
    before = _shared_references(sheet_data) if strings is not None else 0
    patched_rows = set()
    for row in sheet_data.getElementsByTagNameNS(_SHEET_NS, "row"):
        row_number = int(row.getAttribute("r"))
        if row_number not in updates:
            continue
        patched_rows.add(row_number)
        cells = {
            column_index_from_string(cell.getAttribute("r").rstrip("0123456789")): cell
            for cell in row.getElementsByTagNameNS(_SHEET_NS, "c")
        }
        for column, (value, original_type) in sorted(updates[row_number].items()):
            cell = cells.get(column)
            if cell is None:
                cell = _new_sheet_node(row, "c")
                cell.setAttribute("r", f"{get_column_letter(column)}{row_number}")
                next_column = min((key for key in cells if key > column), default=None)
                row.insertBefore(cell, cells.get(next_column))
            _set_cell_value(cell, value, original_type, strings)
    if patched_rows != updates.keys():
        raise ValueError("无法定位原工作簿中的配置行")
    if removed_columns:
        _prune_model_columns(document, sorted(removed_columns))
    after = _shared_references(sheet_data) if strings is not None else 0
    return document.toxml(encoding="utf-8"), after - before


def _patch_workbook(content, sheet_title, updates, removed_columns):
    if not updates and not removed_columns:
        return content
    output = io.BytesIO()
    with ZipFile(io.BytesIO(content)) as original, ZipFile(output, "w") as exported:
        if any(name.startswith("_xmlsignatures/") for name in original.namelist()):
            raise ValueError("无法在保留数字签名的情况下修改工作簿")
        sheet_path = _sheet_path(original, sheet_title)
        if removed_columns:
            _validate_prunable_workbook(original, sheet_path)
        original_strings = original.read(_SHARED_STRINGS) if _SHARED_STRINGS in original.namelist() else None
        strings = _SharedStrings(original_strings) if original_strings is not None else None
        sheet, delta = _patch_sheet(original.read(sheet_path), updates, removed_columns, strings)
        changes = {sheet_path: sheet}
        if strings is not None:
            changes[_SHARED_STRINGS] = strings.data(original_strings, delta)
        exported.comment = original.comment
        for member in original.infolist():
            data = changes[member.filename] if member.filename in changes else original.read(member)
            exported.writestr(member, data)
    return output.getvalue()


def _validate_prunable_workbook(archive, worksheet_path):
    """Avoid breaking formulas or related parts that can reference removed cells."""
    workbook = minidom.parseString(archive.read("xl/workbook.xml"))
    if workbook.getElementsByTagNameNS(_SHEET_NS, "definedName"):
        raise ValueError("原工作簿含有命名区域，暂不能安全删减机型列")
    relation_file = posixpath.join(
        posixpath.dirname(worksheet_path), "_rels", posixpath.basename(worksheet_path) + ".rels"
    )
    if relation_file in archive.namelist():
        raise ValueError("原工作表有关联的图表、批注或链接，暂不能安全删减机型列")
    for name in archive.namelist():
        if name.startswith("xl/worksheets/") and name.endswith(".xml"):
            worksheet = minidom.parseString(archive.read(name))
            if worksheet.getElementsByTagNameNS(_SHEET_NS, "f"):
                raise ValueError("原工作簿含有公式，暂不能安全删减机型列")


def _range_columns(removed, left, right):
    while left <= right and _is_removed(removed, left):
        left += 1
    while right >= left and _is_removed(removed, right):
        right -= 1
    return (left, right) if left <= right else None


def _is_removed(removed, col):
    index = bisect_left(removed, col)
    return index < len(removed) and removed[index] == col


def _shift_col(removed, col):
    return col - bisect_left(removed, col)


def _shift_range(removed, reference):
    left, first_row, right, last_row = range_boundaries(reference)
    if left is None or right is None:
        return reference
    kept = _range_columns(removed, left, right)
    if kept is None:
        return ""
    start = get_column_letter(_shift_col(removed, kept[0])) + str(first_row or "")
    end = get_column_letter(_shift_col(removed, kept[1])) + str(last_row or "")
    return f"{start}:{end}" if start != end else start


def _prune_model_columns(document, removed):
    merge_moves = defaultdict(dict)
    for merge in list(document.getElementsByTagNameNS(_SHEET_NS, "mergeCell")):
        ref = merge.getAttribute("ref")
        left, first_row, right, _ = range_boundaries(ref)
        kept = _range_columns(removed, left, right)
        if kept and kept[0] != left:
            merge_moves[first_row][kept[0]] = left
        ref = _shift_range(removed, ref)
        if ":" in ref:
            merge.setAttribute("ref", ref)
        else:
            merge.parentNode.removeChild(merge)

    for row in document.getElementsByTagNameNS(_SHEET_NS, "row"):
        _prune_row(row, removed, merge_moves.get(int(row.getAttribute("r") or "0"), {}))

    for column in list(document.getElementsByTagNameNS(_SHEET_NS, "col")):
        first, last = int(column.getAttribute("min")), int(column.getAttribute("max"))
        kept = _range_columns(removed, first, last)
        if kept:
            column.setAttribute("min", str(_shift_col(removed, kept[0])))
            column.setAttribute("max", str(_shift_col(removed, kept[1])))
        else:
            column.parentNode.removeChild(column)

    range_nodes = {
        "dimension": "ref", "autoFilter": "ref", "sortState": "ref", "sortCondition": "ref",
        "dataValidation": "sqref", "conditionalFormatting": "sqref",
        "protectedRange": "sqref", "ignoredError": "sqref",
    }
    for tag, attribute in range_nodes.items():
        for node in list(document.getElementsByTagNameNS(_SHEET_NS, tag)):
            refs = [_shift_range(removed, ref) for ref in node.getAttribute(attribute).split()]
            if any(refs):
                node.setAttribute(attribute, " ".join(filter(None, refs)))
            else:
                node.parentNode.removeChild(node)

    for tag, child in (("mergeCells", "mergeCell"), ("dataValidations", "dataValidation"), ("cols", "col")):
        for node in list(document.getElementsByTagNameNS(_SHEET_NS, tag)):
            count = len(node.getElementsByTagNameNS(_SHEET_NS, child))
            if not count:
                node.parentNode.removeChild(node)
            elif node.hasAttribute("count"):
                node.setAttribute("count", str(count))

    for tag in ("pane", "sheetView", "selection"):
        for node in document.getElementsByTagNameNS(_SHEET_NS, tag):
            _shift_sheet_view(node, removed)


def _prune_row(row, removed, merged_sources):
    cells = {
        column_index_from_string(cell.getAttribute("r").rstrip("0123456789")): cell
        for cell in row.getElementsByTagNameNS(_SHEET_NS, "c")
    }
    if row.hasAttribute("spans"):
        row.removeAttribute("spans")
    for destination, source in merged_sources.items():
        cell = cells.get(source)
        if cell is None:
            continue
        replacement = cell.cloneNode(deep=True)
        if destination in cells:
            row.replaceChild(replacement, cells[destination])
        else:
            after = min((col for col in cells if col > destination), default=None)
            row.insertBefore(replacement, cells.get(after))
        kept_row = cell.getAttribute("r").lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        replacement.setAttribute("r", f"{get_column_letter(destination)}{kept_row}")
        cells[destination] = replacement

    for col, cell in cells.items():
        if _is_removed(removed, col):
            row.removeChild(cell)
        else:
            coordinate = _shift_range(removed, cell.getAttribute("r"))
            cell.setAttribute("r", coordinate)


def _shift_sheet_view(node, removed):
    for attribute in ("topLeftCell", "activeCell", "sqref"):
        if node.hasAttribute(attribute):
            original = node.getAttribute(attribute).split()
            refs = " ".join(filter(None, (_shift_range(removed, ref) for ref in original)))
            if not refs and original:
                col, row, _, _ = range_boundaries(original[0])
                refs = f"{get_column_letter(_shift_col(removed, col or 1))}{row or 1}"
            if refs:
                node.setAttribute(attribute, refs)
    if node.hasAttribute("xSplit") and node.getAttribute("state") in ("frozen", "frozenSplit"):
        freeze = int(float(node.getAttribute("xSplit")))
        node.setAttribute("xSplit", str(freeze - bisect_right(removed, freeze)))
