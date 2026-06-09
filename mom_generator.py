from pathlib import Path
from typing import Any, Dict, List
from docx import Document
from docx.shared import RGBColor


def _safe(value: Any, default: str = "To be confirmed") -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def _cell_text(cell) -> str:
    return " ".join(p.text.strip() for p in cell.paragraphs).strip()


def _set_cell(cell, text: str, bold: bool = False):
    cell.text = ""
    paragraph = cell.paragraphs[0]
    run = paragraph.add_run(_safe(text, ""))
    run.bold = bold


def _clear_rows_after_header(table, keep_rows: int = 1):
    while len(table.rows) > keep_rows:
        table._tbl.remove(table.rows[-1]._tr)


def _add_row(table, values: List[str]):
    row = table.add_row()
    for idx, value in enumerate(values):
        if idx < len(row.cells):
            _set_cell(row.cells[idx], value)
    return row


def _replace_in_paragraph(paragraph, mapping: Dict[str, str]):
    # Exact run replacement first, preserving formatting when possible.
    for run in paragraph.runs:
        for key, value in mapping.items():
            if key in run.text:
                run.text = run.text.replace(key, value)


def _replace_everywhere(doc: Document, mapping: Dict[str, str]):
    for p in doc.paragraphs:
        _replace_in_paragraph(p, mapping)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    _replace_in_paragraph(p, mapping)
    for section in doc.sections:
        for area in [section.header, section.footer]:
            for p in area.paragraphs:
                _replace_in_paragraph(p, mapping)
            for table in area.tables:
                for row in table.rows:
                    for cell in row.cells:
                        for p in cell.paragraphs:
                            _replace_in_paragraph(p, mapping)


def _find_table_by_headers(doc: Document, required_headers: List[str], start_index: int = 0):
    for table in doc.tables[start_index:]:
        texts = [_cell_text(cell).lower() for row in table.rows[:2] for cell in row.cells]
        if all(any(header.lower() in text for text in texts) for header in required_headers):
            return table
    return None


def _status_text(status: str) -> str:
    normalized = _safe(status, "Open").lower()
    if normalized == "closed":
        return "✓ Closed"
    if normalized in {"on hold", "hold", "on-hold"}:
        return "• On Hold"
    return "● Open"


def _format_filename(project_name: str) -> str:
    forbidden = '<>:"/\\|?*'
    cleaned = ''.join('_' if ch in forbidden else ch for ch in _safe(project_name, "Generated"))
    return f"{cleaned} - Minutes of Meeting.docx"


def _xml_escape_text(text: str) -> str:
    from xml.sax.saxutils import escape
    return escape(_safe(text, ""), {"\"": "&quot;", "'": "&apos;"})


def _replace_nth(text: str, old: str, new: str, nth: int = 1) -> str:
    start = -1
    for _ in range(nth):
        start = text.find(old, start + 1)
        if start == -1:
            return text
    return text[:start] + new + text[start + len(old):]


def _patch_docx_xml_text(output_path: str, data: Dict[str, Any]):
    # Some parts of the template are stored in text boxes / drawing XML that python-docx cannot edit.
    # This patch updates those placeholders while preserving the original visual template.
    import tempfile
    import zipfile
    from pathlib import Path

    path = Path(output_path)
    header = data.get("meeting_header", {}) or {}
    sign_off = data.get("sign_off", {}) or {}
    decisions = [str(d).strip() for d in (data.get("key_decisions", []) or []) if str(d).strip()]
    if not decisions:
        decisions = ["No formal decisions were recorded."]

    plain_replacements = {
        "#Project Name#": _safe(header.get("project_name")),
        "[Enter Project Name]": _safe(header.get("project_name")),
        "[MoM-XXX]": _safe(header.get("document_ref")),
        "[Enter Meeting Title]": _safe(header.get("meeting_title")),
        "[Room / MS Teams]": _safe(header.get("location_platform")),
        "[DD Month YYYY | HH:MM – HH:MM]": _safe(header.get("date_time")),
        "[DD Month YYYY]": _safe(header.get("next_meeting_date")),
        "Chairperson — Name & Designation": f"Chairperson — {_safe(sign_off.get('chairperson'), _safe(header.get('meeting_moderator')))}",
        "Minutes Prepared By — Name & Designation": f"Minutes Prepared By — {_safe(sign_off.get('minutes_prepared_by'), _safe(header.get('minutes_prepared_by')))}",
    }

    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(path, "r") as zin, zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            content = zin.read(item.filename)
            if item.filename.startswith("word/") and item.filename.endswith(".xml"):
                xml = content.decode("utf-8")
                for old, new in plain_replacements.items():
                    xml = xml.replace(old, _xml_escape_text(new))

                # The footer project placeholder is split across runs in the Word template (# + Project + Name#).
                if "Project " in xml and "Name#" in xml:
                    import re
                    project_xml = _xml_escape_text(_safe(header.get("project_name")))
                    pattern = r"<w:t>#</w:t>(.*?)<w:t xml:space=\"preserve\">Project </w:t>(.*?)<w:t>Name#</w:t>"
                    xml = re.sub(
                        pattern,
                        lambda m: f"<w:t>{project_xml}</w:t>{m.group(1)}<w:t></w:t>{m.group(2)}<w:t></w:t>",
                        xml,
                        count=1,
                        flags=re.DOTALL,
                    )

                if item.filename == "word/document.xml":
                    # Replace the three visible decision placeholders in sequence.
                    decision_values = decisions[:3] + [""] * max(0, 3 - len(decisions[:3]))
                    xml = xml.replace("[Decision statement — be specific and unambiguous]", _xml_escape_text(decision_values[0]))
                    xml = _replace_nth(xml, "[Decision statement]", _xml_escape_text(decision_values[1]), 1)
                    xml = _replace_nth(xml, "[Decision statement]", _xml_escape_text(decision_values[2]), 1)
                content = xml.encode("utf-8")
            zout.writestr(item, content)
    tmp_path.replace(path)


def fill_mom_template(template_path: str, output_path: str, data: Dict[str, Any]) -> str:
    doc = Document(template_path)
    header = data.get("meeting_header", {}) or {}
    sign_off = data.get("sign_off", {}) or {}

    project_name = _safe(header.get("project_name"))
    minutes_prepared_by = _safe(header.get("minutes_prepared_by"))
    moderator = _safe(header.get("meeting_moderator"))

    replacements = {
        "#Project Name#": project_name,
        "[Enter Project Name]": project_name,
        "[MoM-XXX]": _safe(header.get("document_ref")),
        "[Enter Meeting Title]": _safe(header.get("meeting_title")),
        "[Room / MS Teams]": _safe(header.get("location_platform")),
        "[DD Month YYYY | HH:MM – HH:MM]": _safe(header.get("date_time")),
        "[DD Month YYYY]": _safe(header.get("next_meeting_date")),
        "Chairperson — Name & Designation": f"Chairperson — {_safe(sign_off.get('chairperson'), moderator)}",
        "Minutes Prepared By — Name & Designation": f"Minutes Prepared By — {_safe(sign_off.get('minutes_prepared_by'), minutes_prepared_by)}",
    }
    _replace_everywhere(doc, replacements)

    # Header detail table - first table in template.
    if doc.tables:
        header_table = doc.tables[0]
        field_values = {
            "Project Name": project_name,
            "Document Ref.": _safe(header.get("document_ref")),
            "Meeting Title": _safe(header.get("meeting_title")),
            "Location / Platform": _safe(header.get("location_platform")),
            "Date & Time": _safe(header.get("date_time")),
            "Minutes Prepared By": minutes_prepared_by,
            "Meeting Moderator": moderator,
            "Next Meeting Date": _safe(header.get("next_meeting_date")),
        }
        for row in header_table.rows:
            for idx, cell in enumerate(row.cells):
                label = _cell_text(cell).replace("\n", " ").strip()
                for key, value in field_values.items():
                    if key.lower() in label.lower() and idx + 1 < len(row.cells):
                        _set_cell(row.cells[idx + 1], value)

    # Attendance.
    attendance = data.get("attendance", []) or []
    attendance_table = _find_table_by_headers(doc, ["Name", "Department", "Attendance"])
    if attendance_table:
        _clear_rows_after_header(attendance_table, 1)
        if not attendance:
            _add_row(attendance_table, ["To be confirmed", "To be confirmed", "To be confirmed", "To be confirmed"])
        for attendee in attendance:
            _add_row(attendance_table, [
                _safe(attendee.get("name")),
                _safe(attendee.get("department")),
                _safe(attendee.get("role")),
                _safe(attendee.get("attendance"), "Present"),
            ])

    # Agenda & discussion. The template may contain a split table across page 1 and page 2; fill the first matching agenda table.
    agenda = data.get("agenda_discussion", []) or []
    agenda_table = _find_table_by_headers(doc, ["Agenda Item", "Discussion Led By", "Outcome"])
    if agenda_table:
        _clear_rows_after_header(agenda_table, 1)
        if not agenda:
            _add_row(agenda_table, ["1", "To be confirmed", "To be confirmed", "To be confirmed"])
        for idx, item in enumerate(agenda, 1):
            agenda_text = f"{_safe(item.get('agenda_title'))}\n\n{_safe(item.get('discussion_summary'))}"
            _add_row(agenda_table, [
                str(idx),
                agenda_text,
                _safe(item.get("discussion_led_by")),
                _safe(item.get("outcome")),
            ])

    # Key decisions.
    decisions = [d for d in (data.get("key_decisions", []) or []) if str(d).strip()]
    for table in doc.tables:
        flat = " ".join(_cell_text(cell) for row in table.rows for cell in row.cells)
        if "D-01" in flat and "KEY DECISIONS" in flat.upper():
            _clear_rows_after_header(table, 1)
            if decisions:
                for idx, decision in enumerate(decisions[:10], 1):
                    _add_row(table, [f"D-{idx:02d}", _safe(decision)])
            else:
                _add_row(table, ["D-01", "No formal decisions were recorded."])
            break

    # Action tracker.
    actions = data.get("action_items", []) or []
    action_table = _find_table_by_headers(doc, ["Ref #", "Action Item", "Owner", "Due Date", "Status"])
    if action_table:
        _clear_rows_after_header(action_table, 1)
        if not actions:
            _add_row(action_table, ["A-01", "To be confirmed", "To be confirmed", "To be confirmed", "● Open"])
        for idx, action in enumerate(actions[:50], 1):
            _add_row(action_table, [
                f"A-{idx:02d}",
                _safe(action.get("action")),
                _safe(action.get("owner")),
                _safe(action.get("due_date")),
                _status_text(action.get("status", "Open")),
            ])

    # Version history.
    version_history = data.get("version_history", []) or []
    version_table = _find_table_by_headers(doc, ["Version", "Date", "Author", "Description"])
    if version_table:
        _clear_rows_after_header(version_table, 1)
        if not version_history:
            version_history = [
                {"version": "v0.1", "date": "To be confirmed", "author": minutes_prepared_by, "description": "Initial Draft"},
                {"version": "v1.0", "date": "To be confirmed", "author": minutes_prepared_by, "description": "Issued for Review"},
            ]
        for version in version_history:
            _add_row(version_table, [
                _safe(version.get("version"), "v0.1"),
                _safe(version.get("date")),
                _safe(version.get("author"), minutes_prepared_by),
                _safe(version.get("description"), "Initial Draft"),
            ])

    output_path = str(output_path)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path)
    _patch_docx_xml_text(output_path, data)
    return output_path


def suggested_filename(data: Dict[str, Any]) -> str:
    return _format_filename((data.get("meeting_header") or {}).get("project_name", "Generated"))
