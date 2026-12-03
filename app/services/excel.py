"""Excel import / export / template (OpenPyXL)."""
from __future__ import annotations

import io
from datetime import date, datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .styles import (
    FIELD_KEYS, LABELS, TYPES, ValidationError, clean_payload, days_left, normalize_key, _blank,
)

MAX_IMPORT_ROWS = 5000
MAX_IMPORT_BYTES = 10 * 1024 * 1024
DAYS_LEFT_HEADER = "Days Left (auto - ignored on import)"

# Extra header spellings accepted on import (all compared after normalize_key()).
ALIASES = {
    "style_name": ["style name", "style", "style no", "style number", "style code", "style #"],
    "smv": ["smv", "s.m.v", "standard minute value"],
    "category": ["style category", "category", "product category", "garment type", "product type"],
    "buyer": ["buyer name", "buyer", "customer", "brand"],
    "pcd": ["pcd"],
    "delivery_date": ["delivery date", "delivery", "ship date", "ex factory date", "ex-factory date", "shipment date"],
    "order_qty": ["order quantity (pcs)", "order quantity", "order qty", "order qty (pcs)", "quantity", "qty", "order"],
    "fabric_type": ["fabric type", "fabric", "fabrication", "fabric details"],
    "hourly_output": ["approx. hourly output (pcs)", "approximate hourly output (pcs)", "hourly output",
                      "hourly output (pcs)", "output per hour", "pcs per hour", "hourly target"],
    "daily_target": ["daily production target (pcs)", "daily production target", "daily target", "daily output"],
    "monthly_target": ["monthly production target (pcs)", "monthly production target", "monthly target"],
    "balance_qty": ["balance quantity (pcs)", "balance quantity", "balance qty", "balance", "bal qty"],
    "notes": ["additional notes", "notes", "remarks", "note", "comment", "comments"],
}
HEADER_LOOKUP = {}
for _key, _names in ALIASES.items():
    HEADER_LOOKUP[normalize_key(LABELS[_key])] = _key
    for _n in _names:
        HEADER_LOOKUP[normalize_key(_n)] = _key

HEADER_FILL = PatternFill("solid", start_color="5B21B6", end_color="5B21B6")
HEADER_FONT = Font(bold=True, color="FFFFFF")
WIDTHS = {"style_name": 22, "smv": 9, "category": 18, "buyer": 24, "pcd": 14, "delivery_date": 16,
          "order_qty": 16, "fabric_type": 28, "hourly_output": 18, "daily_target": 18,
          "monthly_target": 18, "balance_qty": 16, "notes": 40}


class ImportFileError(Exception):
    pass


def _style_header(ws, headers):
    for col, text in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=text)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[1].height = 34
    ws.freeze_panes = "B2"


def _widths(ws, keys):
    for col, key in enumerate(keys, start=1):
        ws.column_dimensions[get_column_letter(col)].width = WIDTHS.get(key, 16)


def export_styles(records, today=None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Styles"
    headers = [LABELS[k] for k in FIELD_KEYS] + [DAYS_LEFT_HEADER]
    _style_header(ws, headers)
    for row, record in enumerate(sorted(records, key=lambda r: (r.get("style_name") or "").casefold()), start=2):
        for col, key in enumerate(FIELD_KEYS, start=1):
            value = record.get(key)
            if TYPES[key] == "date" and value:
                value = date.fromisoformat(value)
            cell = ws.cell(row=row, column=col, value=value)
            if TYPES[key] == "date" and value:
                cell.number_format = "DD-MMM-YYYY"
            elif TYPES[key] == "int" and value is not None:
                cell.number_format = "#,##0"
        n = days_left(record.get("delivery_date"), today)
        ws.cell(row=row, column=len(FIELD_KEYS) + 1, value=n)
    _widths(ws, FIELD_KEYS + ["days"])
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(ws.max_row, 1)}"
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def build_template() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Styles"
    headers = [LABELS[k] for k in FIELD_KEYS]
    _style_header(ws, headers)
    _widths(ws, FIELD_KEYS)
    guide = wb.create_sheet("How to fill")
    lines = [
        "Style Matrix System - import guide",
        "",
        "1. Fill one row per style on the 'Styles' sheet. Do not rename or reorder the headers.",
        "2. Only Style Name is required. Leave a cell empty if the value is not known - the chatbot will show it as missing.",
        "3. Dates: use a real Excel date or text like 2026-12-31 or 31/12/2026 (day first).",
        "4. Numbers: plain numbers (1200 or 1,200). SMV may have decimals.",
        "5. Style images cannot be imported from Excel. Add them later in the Admin Panel.",
        "6. Style names are matched ignoring capitals, spaces and dashes: 'POLO-2041' = 'polo 2041'.",
    ]
    for i, line in enumerate(lines, start=1):
        guide.cell(row=i, column=1, value=line)
    guide.column_dimensions["A"].width = 110
    guide["A1"].font = Font(bold=True, size=13)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _cell(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def read_rows(data: bytes):
    """Read an .xlsx file and return a list of (excel_row_number, {field_key: raw_value})."""
    if not data:
        raise ImportFileError("The file is empty.")
    if len(data) > MAX_IMPORT_BYTES:
        raise ImportFileError("The file is larger than 10 MB.")
    if data[:2] != b"PK":
        raise ImportFileError("This is not an .xlsx file. In Excel use File > Save As > Excel Workbook (.xlsx).")
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise ImportFileError("The Excel file could not be read. Make sure it is a valid .xlsx file.") from None
    try:
        ws = wb["Styles"] if "Styles" in wb.sheetnames else wb[wb.sheetnames[0]]
        header_map, header_row, rows = None, None, []
        for number, row in enumerate(ws.iter_rows(values_only=True), start=1):
            if header_map is None:
                found = {}
                for idx, cell in enumerate(row):
                    key = HEADER_LOOKUP.get(normalize_key(cell)) if cell is not None else None
                    if key and key not in found.values():
                        found[idx] = key
                if "style_name" in found.values():
                    header_map, header_row = found, number
                elif number >= 10:
                    break
                continue
            values = {key: _cell(row[idx]) if idx < len(row) else None for idx, key in header_map.items()}
            if all(_blank(v) for v in values.values()):
                continue
            rows.append((number, values))
            if len(rows) > MAX_IMPORT_ROWS:
                raise ImportFileError(f"Too many rows. Import at most {MAX_IMPORT_ROWS} styles at a time.")
        if header_map is None:
            raise ImportFileError(
                "Could not find a 'Style Name' column in the first 10 rows. "
                "Download the template and copy your data into it."
            )
        return rows, sorted(set(header_map.values()), key=FIELD_KEYS.index)
    finally:
        wb.close()


def import_styles(service, data: bytes, mode: str = "skip"):
    """Import rows into the database.

    mode "skip":   styles that already exist are left untouched.
    mode "update": existing styles are updated with the non-empty cells of the file.
    Returns a report dict.
    """
    if mode not in ("skip", "update"):
        raise ImportFileError("Import mode must be 'skip' or 'update'.")
    rows, columns = read_rows(data)
    report = {"rows_read": len(rows), "created": 0, "updated": 0, "skipped": 0,
              "errors": [], "duplicates": [], "columns": [LABELS[c] for c in columns]}
    if not rows:
        return report

    service.db.backup("before-import")
    existing = {}
    for record in service.db.all():
        existing.setdefault(normalize_key(record.get("style_name")), record)
    seen_in_file = {}
    new_records, updates = [], []
    now = datetime.now().isoformat(timespec="seconds")

    for number, raw in rows:
        name_preview = str(raw.get("style_name") or "").strip()
        try:
            cleaned = clean_payload(raw, require_name=True)
        except ValidationError as exc:
            report["errors"].append({"row": number, "style": name_preview,
                                     "message": "; ".join(f"{LABELS[k]}: {v}" for k, v in exc.errors.items())})
            continue
        key = normalize_key(cleaned["style_name"])
        if key in seen_in_file:
            report["duplicates"].append({"row": number, "style": cleaned["style_name"],
                                         "message": f"Same style as row {seen_in_file[key]} in this file - skipped"})
            report["skipped"] += 1
            continue
        seen_in_file[key] = number
        if key in existing:
            if mode == "skip":
                report["duplicates"].append({"row": number, "style": cleaned["style_name"],
                                             "message": "Already in the database - skipped"})
                report["skipped"] += 1
            else:
                changes = {k: v for k, v in cleaned.items() if v is not None}
                changes["updated_at"] = now
                changes["is_sample"] = False
                updates.append((existing[key]["id"], changes))
            continue
        record = {k: cleaned.get(k) for k in FIELD_KEYS}
        record.update({"image": None, "created_at": now, "updated_at": now})
        new_records.append(record)

    service.db.insert_many(new_records)
    for record_id, changes in updates:
        service.db.update(record_id, changes)
    report["created"] = len(new_records)
    report["updated"] = len(updates)
    return report
