"""Service-level tests: validation, duplicates, search, Excel, AI guards, persistence."""
import io
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import Workbook, load_workbook  # noqa: E402

from app.services import ai, excel, search  # noqa: E402
from app.services.styles import (  # noqa: E402
    DuplicateError, ValidationError, clean_payload, days_label, normalize_key, parse_date, present,
)
from tests.helpers import STYLE, FakeOllama, new_context, tmpdir  # noqa: E402


def _ctx(**kw):
    return new_context(tmpdir(), **kw)


# ---------------------------------------------------------------- validation
def test_normalize_key_ignores_case_space_dash():
    assert normalize_key("POLO-2041") == normalize_key("polo 2041") == normalize_key("Polo_2041") == "polo2041"


def test_clean_payload_parses_numbers_and_dates():
    data = clean_payload(STYLE)
    assert data["order_qty"] == 10000 and data["smv"] == 12.5 and data["delivery_date"] == "2026-12-30"


def test_dates_day_first_and_excel_datetime():
    assert parse_date("31/12/2026") == "2026-12-31"
    assert parse_date("05-03-2026") == "2026-03-05"  # day first
    assert parse_date(__import__("datetime").datetime(2026, 5, 4)) == "2026-05-04"


def test_validation_errors_are_reported_per_field():
    try:
        clean_payload({"style_name": "", "order_qty": "abc", "delivery_date": "nope", "smv": "-3"})
        raise AssertionError("should fail")
    except ValidationError as exc:
        assert set(exc.errors) == {"style_name", "order_qty", "delivery_date", "smv"}


def test_blank_values_become_none_not_zero():
    data = clean_payload({"style_name": "X1", "order_qty": "", "buyer": "  "})
    assert data["order_qty"] is None and data["buyer"] is None


def test_days_left_labels():
    assert days_label(0) == "Due today" and days_label(1) == "1 day left"
    assert days_label(12) == "12 days left" and days_label(-3) == "Overdue by 3 days"


# --------------------------------------------------------------------- CRUD
def test_create_update_delete_and_persistence():
    tmp = tmpdir()
    ctx = new_context(tmp)
    created = ctx.styles.create(STYLE)
    assert created["id"] and created["style_name"] == "ABC-100"
    ctx.styles.update(created["id"], {"buyer": "New Buyer", "order_qty": "500"})
    ctx.db.close()
    # re-open the same database file: data must still be there
    ctx2 = new_context(tmp)
    again = ctx2.styles.get(created["id"])
    assert again["buyer"] == "New Buyer" and again["order_qty"] == 500 and again["smv"] == 12.5
    assert ctx2.styles.delete(created["id"]) is True
    assert ctx2.styles.get(created["id"]) is None and ctx2.db.count() == 0


def test_duplicate_detection_on_create_and_update():
    ctx = _ctx()
    first = ctx.styles.create({"style_name": "POLO-1"})
    other = ctx.styles.create({"style_name": "TEE-2"})
    try:
        ctx.styles.create({"style_name": "polo 1"})
        raise AssertionError("duplicate not detected")
    except DuplicateError as exc:
        assert exc.existing["id"] == first["id"]
    try:
        ctx.styles.update(other["id"], {"style_name": "Polo_1"})
        raise AssertionError("duplicate not detected on update")
    except DuplicateError:
        pass
    ctx.styles.update(first["id"], {"style_name": "POLO-1", "buyer": "ok"})  # same record: allowed


def test_duplicate_groups_found_in_existing_data():
    ctx = _ctx()
    ctx.db.insert({"style_name": "AB-1"})
    ctx.db.insert({"style_name": "ab 1"})
    ctx.db.insert({"style_name": "ZZ"})
    groups = ctx.styles.duplicate_groups()
    assert len(groups) == 1 and len(groups[0]["styles"]) == 2


def test_missing_fields_reported_never_invented():
    ctx = _ctx()
    rec = ctx.styles.create({"style_name": "ONLY-NAME"})
    card = present(rec)
    assert card["hourly_output"] is None and card["order_qty"] is None and card["days_left"] is None
    assert "Approx. Hourly Output (PCS)" in card["missing"] and "Style Image" in card["missing"]


def test_days_left_is_calculated_from_delivery_date():
    ctx = _ctx()
    when = (date.today() + timedelta(days=9)).isoformat()
    card = present(ctx.styles.create({"style_name": "D1", "delivery_date": when}))
    assert card["days_left"] == 9 and card["days_label"] == "9 days left" and card["delivery_status"] == "soon"


def test_stats():
    ctx = _ctx()
    ctx.styles.create({"style_name": "A1", "buyer": "B1", "category": "Tee", "order_qty": 100, "balance_qty": 40})
    ctx.styles.create({"style_name": "A2", "buyer": "B1", "category": "Polo", "order_qty": 50, "balance_qty": 10})
    s = ctx.styles.stats()
    assert s["total_styles"] == 2 and s["total_order_qty"] == 150 and s["total_balance_qty"] == 50 and s["buyer_count"] == 1


def test_list_search_sort_and_paging():
    ctx = _ctx()
    for i in range(1, 8):
        ctx.styles.create({"style_name": f"S-{i:02d}", "buyer": "Acme" if i % 2 else "Zed", "order_qty": i * 10})
    page = ctx.styles.list(query="acme", page=1, page_size=3, sort="order_qty", descending=True)
    assert page["total"] == 4 and page["pages"] == 2 and page["items"][0]["order_qty"] == 70


# ---------------------------------------------------------------- chatbot
def _bot(**kw):
    ctx = _ctx(**kw)
    for name, extra in [("POLO-2041", {"buyer": "Northline", "hourly_output": 130}), ("POLO-2042", {}),
                        ("TEE-1187", {"order_qty": 48000}), ("SHIRT-9", {})]:
        ctx.styles.create({"style_name": name, **extra})
    return ctx


def test_chat_exact_partial_spaces_and_case():
    bot = _bot().chat
    assert [s["style_name"] for s in bot.reply("tee-1187")["styles"]] == ["TEE-1187"]
    assert [s["style_name"] for s in bot.reply("tee 1187")["styles"]] == ["TEE-1187"]
    partial = bot.reply("polo")
    assert partial["type"] == "styles" and len(partial["styles"]) == 2
    r = bot.reply("Please show me the details of style POLO-2041?")
    assert [s["style_name"] for s in r["styles"]] == ["POLO-2041"] and r["styles"][0]["hourly_output"] == 130


def test_chat_returns_database_values_and_missing_marker():
    bot = _bot().chat
    card = bot.reply("TEE-1187")["styles"][0]
    assert card["order_qty"] == 48000 and card["buyer"] is None and "Buyer Name" in card["missing"]


def test_chat_not_found_is_honest_with_suggestions():
    r = _bot().chat.reply("POLO-2014")
    assert r["type"] == "not_found" and r["styles"] == [] and "POLO-2041" in r["suggestions"]
    assert "not guess" in r["reply"]
    assert _bot().chat.reply("zzzzqq")["type"] == "not_found"


def test_chat_small_talk_does_not_match_styles():
    bot = _bot().chat
    assert bot.reply("hi")["type"] == "greeting"          # "hi" is inside "SHIRT-9" - must not match
    assert bot.reply("help")["type"] == "help"
    assert bot.reply("list styles")["type"] == "list" and len(bot.reply("list styles")["suggestions"]) == 4
    assert "4 styles" in bot.reply("how many styles do you have")["reply"]


def test_chat_empty_database_message():
    r = _ctx().chat.reply("anything")
    assert r["type"] == "empty" and r["styles"] == []


# --------------------------------------------------------------------- AI
def test_ai_status_variants():
    ctx = _ctx(AI_ENABLED="true", OLLAMA_HOST="http://127.0.0.1:9")
    assert ctx.ollama.status()["online"] is False
    fake = FakeOllama(models=["qwen3:0.6b"])
    try:
        ctx = _ctx(AI_ENABLED="true", OLLAMA_HOST=fake.url)
        st = ctx.ollama.status()
        assert st["online"] and st["model_installed"]
        fake.models = ["other:1b"]
        assert ctx.ollama.status()["model_installed"] is False
    finally:
        fake.stop()
    assert _ctx(AI_ENABLED="false").ollama.status()["enabled"] is False


def test_ai_extraction_used_only_when_needed_and_must_appear_in_message():
    fake = FakeOllama(reply="TEE-1187")
    try:
        ctx = _bot(AI_ENABLED="true", OLLAMA_HOST=fake.url)
        # name written with a typo-free token the rule engine already finds -> AI not called
        ctx.chat.reply("show me TEE-1187")
        assert fake.calls == []
        # AI proposes a name that is NOT in the message -> rejected, no invented match
        fake.reply = "TEE-1187"
        r = ctx.chat.reply("what is the status of my blue cotton order please")
        assert fake.calls and r["type"] == "not_found"
    finally:
        fake.stop()


def test_ai_summary_rejects_invented_numbers():
    fake = FakeOllama(reply="POLO-2041 has an order of 99999 pcs.")
    try:
        ctx = _bot(AI_ENABLED="true", OLLAMA_HOST=fake.url)
        rid = ctx.chat.reply("POLO-2041")["styles"][0]["id"]
        out = ctx.chat.summary_for(rid)
        assert out["source"] == "template" and "99999" not in out["summary"]
        fake.reply = "<think>hmm</think>POLO-2041 is a style for Northline running about 130 pcs per hour."
        out = ctx.chat.summary_for(rid)
        assert out["source"] == "ai" and "130" in out["summary"] and "think" not in out["summary"]
    finally:
        fake.stop()


def test_ai_down_falls_back_without_error():
    ctx = _bot(AI_ENABLED="true", OLLAMA_HOST="http://127.0.0.1:9")
    rid = ctx.chat.reply("POLO-2041")["styles"][0]["id"]
    assert ctx.chat.summary_for(rid)["source"] == "template"
    assert ctx.chat.reply("TEE-1187")["styles"]  # search unaffected


def test_numbers_guard_helpers():
    assert ai.summary_is_grounded("Order of 24,000 pcs, 12 days left.", "Order quantity: 24000 pcs\nDays left: 12")
    assert not ai.summary_is_grounded("About 500 pcs.", "Order quantity: 24000 pcs")


# ------------------------------------------------------------------ Excel
def test_export_then_import_round_trip():
    src = _ctx()
    src.styles.create(STYLE)
    src.styles.create({"style_name": "NO-DATA"})
    data = excel.export_styles(src.db.all())
    wb = load_workbook(io.BytesIO(data))
    ws = wb["Styles"]
    assert ws["A1"].value == "Style Name" and ws["A2"].value == "ABC-100"
    dst = _ctx()
    report = excel.import_styles(dst.styles, data)
    assert report["created"] == 2 and not report["errors"]
    got = {r["style_name"]: r for r in dst.db.all()}
    assert got["ABC-100"]["order_qty"] == 10000 and got["ABC-100"]["delivery_date"] == "2026-12-30"
    assert got["NO-DATA"]["order_qty"] is None


def _xlsx(rows, headers=None):
    wb = Workbook()
    ws = wb.active
    ws.append(headers or ["Style No", "Buyer", "Qty", "Delivery", "Hourly Output"])
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_import_modes_duplicates_errors_and_aliases():
    ctx = _ctx()
    ctx.styles.create({"style_name": "EXIST-1", "buyer": "Old", "order_qty": 5})
    rows = [["exist 1", "New", 10, "31/12/2026", 50], ["NEW-1", "B", "1,200", "2026-11-30", 80],
            ["new-1", "B", 5, None, None], ["BAD-1", "B", "abc", "2026-01-01", 1], [None, None, None, None, None]]
    rep = excel.import_styles(ctx.styles, _xlsx(rows), mode="skip")
    assert rep["created"] == 1 and rep["skipped"] == 2 and len(rep["errors"]) == 1 and rep["errors"][0]["row"] == 5
    assert ctx.styles.find_by_key("exist1")["buyer"] == "Old"          # skip mode keeps old data
    rep = excel.import_styles(ctx.styles, _xlsx([["EXIST-1", "New", None, None, 77]]), mode="update")
    rec = ctx.styles.find_by_key("exist1")
    assert rep["updated"] == 1 and rec["buyer"] == "New" and rec["hourly_output"] == 77 and rec["order_qty"] == 5


def test_import_rejects_bad_files():
    ctx = _ctx()
    for bad in (b"", b"not an excel file", _xlsx([], headers=["Foo", "Bar"])):
        try:
            excel.import_styles(ctx.styles, bad)
            raise AssertionError("should have failed")
        except excel.ImportFileError:
            pass


def test_import_makes_backup_and_template_is_valid():
    ctx = _ctx()
    ctx.styles.create({"style_name": "KEEP"})
    excel.import_styles(ctx.styles, _xlsx([["N-1", "B", 1, None, None]]))
    assert list((ctx.db.path.parent / "backups").glob("*before-import*.json"))
    wb = load_workbook(io.BytesIO(excel.build_template()))
    assert wb["Styles"]["A1"].value == "Style Name" and "How to fill" in wb.sheetnames


def test_bundled_sample_excel_imports():
    from tests.helpers import ROOT
    ctx = new_context(tmpdir(), SEED_SAMPLE_DATA="true")  # the file is meant to be imported on top of the demo data
    rep = excel.import_styles(ctx.styles, (ROOT / "data" / "sample_import.xlsx").read_bytes())
    assert rep["created"] == 2 and rep["skipped"] == 1 and not rep["errors"]


# ----------------------------------------------------------- sample data
def test_sample_seed_and_removal():
    tmp = tmpdir()
    ctx = new_context(tmp, SEED_SAMPLE_DATA="true")
    assert ctx.db.count() == 8
    swt = ctx.styles.find_by_key("swt2266")
    assert "Fabric Type" in present(swt)["missing"] and present(swt)["hourly_output"] is None
    mine = ctx.styles.create({"style_name": "MINE-1"})
    assert ctx.styles.remove_samples() == 8 and ctx.db.count() == 1 and ctx.styles.get(mine["id"])
    assert not [p for p in ctx.images.folder.iterdir() if p.name.startswith("sample-")]
