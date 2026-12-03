"""Create data/sample_import.xlsx (an example file for testing the Excel import)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpyxl import load_workbook  # noqa: E402
from app.services import excel  # noqa: E402
from app.services.seed import load_sample_records  # noqa: E402
from app.services.styles import FIELD_KEYS  # noqa: E402

import io  # noqa: E402


def main():
    rows = load_sample_records(ROOT / "data" / "sample_styles.json")
    # Two NEW styles for the import demo + one that already exists in the demo data.
    extra = [
        {"style_name": "CRP-6120", "smv": 15.5, "category": "Cargo Pants", "buyer": "Alderwood Outdoor",
         "pcd": "2026-12-20", "delivery_date": "2027-01-25", "order_qty": 7500,
         "fabric_type": "Cotton Ripstop 200 GSM", "hourly_output": 99, "daily_target": 792,
         "monthly_target": 20592, "balance_qty": 7500, "notes": "Imported from sample_import.xlsx"},
        {"style_name": "TNK-3090", "smv": 5.2, "category": "Tank Top", "buyer": "Harbor & Pine",
         "delivery_date": "2027-01-10", "order_qty": 30000, "fabric_type": "Rib 180 GSM"},
        {**rows[0]},  # POLO-2041 - duplicate of a demo style
    ]
    wb = load_workbook(io.BytesIO(excel.build_template()))
    ws = wb["Styles"]
    for r, item in enumerate(extra, start=2):
        for c, key in enumerate(FIELD_KEYS, start=1):
            value = item.get(key)
            ws.cell(row=r, column=c, value=value)
    target = ROOT / "data" / "sample_import.xlsx"
    wb.save(target)
    print("Written", target)


if __name__ == "__main__":
    main()
