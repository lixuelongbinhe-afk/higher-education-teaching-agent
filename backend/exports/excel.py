"""Excel 导出，默认不包含原始答案、代码和内部备注。"""

from __future__ import annotations

import html
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shared.enums import TaskKind
from shared.models import ExcelExportRequest, TrendQuery


def escape_excel_formula(value: Any) -> Any:
    if isinstance(value, str) and value[:1] in {"=", "+", "-", "@"}:
        return "'" + value
    return value


@dataclass(frozen=True, slots=True)
class TrustedFormula:
    formula: str
    result: float | int = 0


class ExcelExporter:
    def __init__(self, task_service, data_provider, *, read_only: bool = False) -> None:
        self._tasks = task_service
        self._data = data_provider
        self.read_only = read_only

    def submit(self, request: ExcelExportRequest, context=None):
        output = Path(request.output_path)
        if output.suffix.lower() != ".xlsx":
            raise ValueError("Excel 导出目标必须是 .xlsx 文件。")
        if output.exists():
            raise ValueError("目标文件已存在，请选择另一个导出路径。")

        def runner(_cancel_event):
            output.parent.mkdir(parents=True, exist_ok=True)
            data = self._data(request)
            self._write(output, request, data)
            return str(output)

        return self._tasks.submit(TaskKind.EXPORT, "导出 Excel 成绩表", runner, context=context, total=1)

    def _write(self, output: Path, request: ExcelExportRequest, data: dict[str, list[list[Any]]]) -> None:
        try:
            import xlsxwriter
            workbook = xlsxwriter.Workbook(str(output))
            workbook.set_properties({"title": "高校教学智能体成绩导出"})
            for sheet_name in request.sheets:
                worksheet = workbook.add_worksheet(sheet_name[:31])
                rows = data.get(sheet_name, [])
                for r, row in enumerate(rows):
                    for c, value in enumerate(row):
                        if isinstance(value, TrustedFormula):
                            worksheet.write_formula(r, c, value.formula, None, value.result)
                        else:
                            worksheet.write(r, c, escape_excel_formula(value))
            chart_sheet = data.get("趋势图", [])
            if chart_sheet and "趋势图" in request.sheets:
                worksheet = workbook.get_worksheet_by_name("趋势图")
                chart = workbook.add_chart({"type": "line"})
                if len(chart_sheet) > 1:
                    chart.add_series({"name": "平均分", "categories": ["趋势图", 1, 0, len(chart_sheet), 0], "values": ["趋势图", 1, 1, len(chart_sheet), 1]})
                    worksheet.insert_chart("D2", chart)
            workbook.close()
            return
        except ImportError:
            self._write_minimal_xlsx(output, request, data)

    @staticmethod
    def _write_minimal_xlsx(output: Path, request: ExcelExportRequest, data: dict[str, list[list[Any]]]) -> None:
        # 仅用于缺少可选依赖的开发环境；正式包使用 XlsxWriter。
        content_types = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/_rels/workbook.xml.rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>']
        rels = ['<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>']
        sheets_xml = "".join(f'<sheet name="{html.escape(name[:31])}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, name in enumerate(request.sheets))
        workbook = [f'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{sheets_xml}</sheets></workbook>']
        workbook_rels = [f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(f"<Relationship Id=\"rId{i + 1}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" Target=\"worksheets/sheet{i + 1}.xml\"/>" for i in range(len(request.sheets)))}</Relationships>']
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", "".join(content_types) + "</Types>")
            archive.writestr("_rels/.rels", rels[0])
            archive.writestr("xl/workbook.xml", workbook[0])
            archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels[0])
            for index, name in enumerate(request.sheets, start=1):
                rows = data.get(name, [])
                row_xml = []
                for row_number, row in enumerate(rows, start=1):
                    cells = []
                    for col, value in enumerate(row):
                        ref = f"{chr(65 + min(col, 25))}{row_number}"
                        safe = value.result if isinstance(value, TrustedFormula) else escape_excel_formula(value)
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{html.escape(str(safe if safe is not None else ""))}</t></is></c>')
                    row_xml.append(f'<row r="{row_number}">{"".join(cells)}</row>')
                archive.writestr(f"xl/worksheets/sheet{index}.xml", f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{"".join(row_xml)}</sheetData></worksheet>')
