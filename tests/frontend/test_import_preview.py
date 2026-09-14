from uuid import uuid4

from shared.models import ImportPreview, ImportPreviewRow, ImportRowIssue


def make_preview(issues=(), rows=2):
    return ImportPreview(
        preview_id=uuid4(), kind="submissions",
        rows=[ImportPreviewRow(row=i, values={"学生": f"S00{i}", "答案": "x"})
              for i in range(1, rows + 1)],
        issues=list(issues),
    )


def test_clean_preview_allows_confirm(qtbot):
    from frontend.widgets.import_preview import ImportPreviewWidget
    widget = ImportPreviewWidget()
    qtbot.addWidget(widget)
    widget.set_preview(make_preview())
    assert widget.confirm_button.isEnabled()
    assert widget.table.rowCount() == 2


def test_errors_block_confirm(qtbot):
    from frontend.widgets.import_preview import ImportPreviewWidget
    widget = ImportPreviewWidget()
    qtbot.addWidget(widget)
    preview = make_preview(issues=[ImportRowIssue(row=1, field="学生", message="学号重复")])
    widget.set_preview(preview)
    assert not widget.confirm_button.isEnabled()
    assert "学号重复" in widget.issues_label.text()


def test_warnings_shown_but_not_blocking(qtbot):
    from frontend.widgets.import_preview import ImportPreviewWidget
    widget = ImportPreviewWidget()
    qtbot.addWidget(widget)
    preview = make_preview(issues=[ImportRowIssue(
        row=2, level="warning", message="文件编码为 GBK，已自动转换")])
    widget.set_preview(preview)
    assert widget.confirm_button.isEnabled()
    assert "GBK" in widget.issues_label.text()
    assert "警告 1" in widget.summary_label.text()


def test_edited_rows_reflect_table_changes(qtbot):
    from frontend.widgets.import_preview import ImportPreviewWidget
    widget = ImportPreviewWidget()
    qtbot.addWidget(widget)
    widget.set_preview(make_preview())
    widget.table.item(0, 1).setText("修正后的答案")
    rows = widget.edited_rows()
    assert rows[0]["答案"] == "修正后的答案"
