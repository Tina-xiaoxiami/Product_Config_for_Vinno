"""只读读取工作簿内容，供应用内在线预览使用。

浏览器无法内嵌渲染 xlsx，故由后端读出单元格文本、前端自行画表；
原件本身仍按原地址下载，不做任何改写。
"""

from __future__ import annotations

from datetime import datetime, time
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl import load_workbook


MAX_PREVIEW_ROWS = 500
MAX_PREVIEW_COLUMNS = 40
_PREVIEWABLE_SUFFIXES = {".xls", ".xlsx", ".xlsm"}


class WorkbookPreviewError(ValueError):
    """工作簿无法在线预览。"""


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.time() == time.min:
            return value.strftime("%Y-%m-%d")
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_workbook_preview(
    source: str | Path | bytes,
    *,
    file_name: str | None = None,
    focus_sheet: str | None = None,
    focus_row: int | None = None,
    max_rows: int = MAX_PREVIEW_ROWS,
    max_columns: int = MAX_PREVIEW_COLUMNS,
) -> dict:
    """按工作表返回单元格文本，定位超出默认预览范围的引用行。"""

    target = None if isinstance(source, bytes) else Path(source)
    if target is not None and not target.is_file():
        raise FileNotFoundError(target)
    suffix = Path(file_name or target or "").suffix.lower()
    if suffix not in _PREVIEWABLE_SUFFIXES:
        raise WorkbookPreviewError("该表格格式暂不支持在线预览，请下载原件查看")

    def start_row(name: str, height: int) -> int:
        if name == focus_sheet and focus_row is not None and max_rows < focus_row <= height:
            return min(focus_row - min(12, max_rows - 1), height - max_rows + 1)
        return 1

    def sheet_preview(name, height, width, start, values):
        rows = [[_cell_text(value) for value in row] for row in values]
        return {
            "name": name,
            "row_start": start,
            "rows": rows,
            "truncated": start > 1 or height > max_rows or width > max_columns,
        }

    if suffix == ".xls":
        import xlrd
        from app.services.overseas_registration_preview import _xlrd_cell_value

        try:
            workbook = xlrd.open_workbook(
                filename=str(target) if target else None,
                file_contents=source if isinstance(source, bytes) else None,
                on_demand=True,
            )
        except (xlrd.XLRDError, OSError, ValueError) as error:
            raise WorkbookPreviewError("无法读取旧版 Excel 原件") from error
        try:
            sheets = []
            for sheet in workbook.sheets():
                start = start_row(sheet.name, sheet.nrows)
                values = (
                    (_xlrd_cell_value(cell, workbook) for cell in sheet.row_slice(index, end_colx=max_columns))
                    for index in range(start - 1, min(sheet.nrows, start - 1 + max_rows))
                )
                sheets.append(sheet_preview(sheet.name, sheet.nrows, sheet.ncols, start, values))
            return {"sheets": sheets}
        finally:
            workbook.release_resources()

    if isinstance(source, bytes):
        from app.services.knowledge_content import KnowledgeContentError, validate_office_package

        try:
            validate_office_package(source, ".xlsx", xml_only=True)
        except KnowledgeContentError as error:
            raise WorkbookPreviewError(str(error)) from error
        except (BadZipFile, ParseError, ValueError) as error:
            raise WorkbookPreviewError("无法读取 Excel 原件") from error
    try:
        workbook = load_workbook(target if target else BytesIO(source), read_only=True, data_only=True, keep_links=False)
    except (BadZipFile, OSError, ValueError) as error:
        raise WorkbookPreviewError("无法读取 Excel 原件") from error
    try:
        sheets = []
        for sheet in workbook.worksheets:
            if sheet.max_row is None or sheet.max_column is None:
                sheet.calculate_dimension(force=True)
            start = start_row(sheet.title, sheet.max_row or 0)
            values = sheet.iter_rows(
                min_row=start, max_row=min(sheet.max_row or 0, start - 1 + max_rows),
                max_col=min(sheet.max_column or 0, max_columns), values_only=True,
            )
            sheets.append(sheet_preview(sheet.title, sheet.max_row or 0, sheet.max_column or 0, start, values))
        return {"sheets": sheets}
    finally:
        workbook.close()


CITATION_WORKBOOK_SUFFIXES = frozenset({".xls", ".xlsx"})
HEADER_LABELS = frozenset({"型号", "机型", "模式", "探头", "电池", "功耗", "测试项目", "项目", "参数",
                           "model", "mode", "probe", "battery", "condition", "runtime", "duration"})


def read_cited_workbook_rows(
    data: bytes | BinaryIO, suffix: str, sheets: dict[str, set[int]] | None, *, read_only: bool = False,
) -> list[dict]:
    """Read original, 1-based rows including hidden rows, grouped by their source header."""
    from collections import defaultdict
    from io import BytesIO
    from openpyxl.utils import get_column_letter
    from app.services.knowledge_content import MAX_OFFICE_CELLS, validate_office_package

    def groups(sheet_name, grid, hidden, merged):
        results = defaultdict(list)
        header = None
        requested = sheets[sheet_name] if sheets is not None else set(range(1, len(grid) + 1))
        if not requested or max(requested) > len(grid) or min(requested) < 1:
            raise WorkbookPreviewError(f"工作表「{sheet_name}」的引用行超出原表范围")
        for number, cells in enumerate(grid, 1):
            if sum(value.strip().casefold() in HEADER_LABELS for value in cells) >= 2:
                header = number
            if number in requested and (sheets is not None or any(cells)):
                # Charging lines in a discharge sheet use a different layout.
                valid_header = None if any("充电" in value for value in cells) and not any(
                    value.strip().casefold() in {"v8bat", "v9bat"} for value in cells
                ) else header
                row = {"row_number": number, "hidden": hidden(number), "cells": cells}
                if sheets is None:
                    row["merged_context"] = {i: grid[top][i] for top, bottom, i in merged if top < number - 1 < bottom}
                results[valid_header].append(row)
        for header_row, rows in results.items():
            heading = grid[header_row - 1] if header_row else []
            used = [index for index in range(max(map(len, [heading] + [r["cells"] for r in rows])))
                    if (index < len(heading) and heading[index].strip())
                    or any(index < len(r["cells"]) and r["cells"][index].strip() for r in rows)]
            cols = [heading[i].strip() if i < len(heading) and heading[i].strip() else get_column_letter(i + 1)
                    for i in used]
            display_rows = []
            for row in rows:
                values = row["cells"]
                display = {**row, "cells": [values[i] if i < len(values) else "" for i in used]}
                if sheets is None:
                    display["merged_context"] = {index: row["merged_context"][i] for index, i in enumerate(used)
                                                 if i in row["merged_context"]}
                display_rows.append(display)
            yield {"sheet_name": sheet_name, "header_row": header_row, "columns": cols,
                   "column_letters": [get_column_letter(i + 1) for i in used], "rows": display_rows}

    try:
        if suffix == ".xls":
            import xlrd
            from app.services.overseas_registration_preview import _xlrd_cell_value

            book = xlrd.open_workbook(file_contents=data, formatting_info=True, on_demand=True)
            try:
                results = []
                for name in (sheets if sheets is not None else book.sheet_names()):
                    sheet = book.sheet_by_name(name)
                    last_row = max(sheets[name]) if sheets is not None else sheet.nrows
                    if sheet.nrows * sheet.ncols > MAX_OFFICE_CELLS:
                        raise WorkbookPreviewError("旧版工作表超过预览上限")
                    grid = [[_cell_text(_xlrd_cell_value(cell, book)) for cell in sheet.row(index)]
                            for index in range(min(sheet.nrows, last_row))]
                    merged = [(top, bottom, first) for top, bottom, first, last in sheet.merged_cells
                              if bottom - top > 1 and last - first == 1]
                    results.extend(groups(name, grid, lambda n: bool(getattr(sheet.rowinfo_map.get(n - 1), "hidden", False)), merged))
                return results
            finally:
                book.release_resources()
        if suffix != ".xlsx":
            raise WorkbookPreviewError("引用表格格式暂不支持")
        if read_only and not sheets:
            raise WorkbookPreviewError("大工作簿必须指定引用行")
        validate_office_package(data, suffix, xml_only=read_only)
        workbook = load_workbook(BytesIO(data) if isinstance(data, bytes) else data,
                                 data_only=True, keep_links=False, read_only=read_only)
        try:
            results = []
            for name in (sheets if sheets is not None else workbook.sheetnames):
                sheet = workbook[name]
                height = min(sheet.max_row, max(sheets[name])) if sheets is not None else sheet.max_row
                if height * sheet.max_column > MAX_OFFICE_CELLS:
                    raise WorkbookPreviewError("工作表超过预览上限")
                grid = [[_cell_text(value) for value in row] for row in
                        sheet.iter_rows(max_row=height, values_only=True)]
                if read_only:
                    from xml.etree.ElementTree import iterparse

                    hidden = set()
                    with sheet._get_source() as xml:
                        for _, element in iterparse(xml, events=("end",)):
                            if element.tag.endswith("}row") and element.get("hidden") in ("1", "true"):
                                hidden.add(int(element.get("r")))
                            element.clear()
                    results.extend(groups(name, grid, hidden.__contains__, []))
                else:
                    merged = [(r.min_row - 1, r.max_row, r.min_col - 1) for r in sheet.merged_cells.ranges
                              if r.min_row < r.max_row and r.min_col == r.max_col]
                    results.extend(groups(name, grid, lambda n: bool(getattr(sheet.row_dimensions.get(n), "hidden", False)), merged))
            return results
        finally:
            workbook.close()
    except WorkbookPreviewError:
        raise
    except Exception as error:
        raise WorkbookPreviewError("无法读取引用工作表或指定行，请查看原件") from error
