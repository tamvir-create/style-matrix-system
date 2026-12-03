"""HTTP-level tests: admin login, access control, CRUD, images, Excel, chatbot, persistence."""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import load_workbook  # noqa: E402
from PIL import Image  # noqa: E402

from tests.helpers import ADMIN_PASS, ADMIN_USER, HDR, STYLE, new_client, tmpdir  # noqa: E402


def _png(size=(80, 60), color=(200, 40, 160)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


# ------------------------------------------------------------------ auth
def test_pages_are_served():
    c = new_client(tmpdir(), login=False)
    assert c.get("/").status_code == 200 and "Style Matrix System" in c.get("/").text
    assert c.get("/admin").status_code == 200
    assert c.get("/static/js/chat.js").status_code == 200


def test_admin_routes_require_login():
    c = new_client(tmpdir(), login=False)
    for method, url in [("get", "/api/admin/styles"), ("get", "/api/admin/stats"), ("get", "/api/admin/export"),
                        ("get", "/api/admin/duplicates"), ("delete", "/api/admin/styles/1")]:
        assert getattr(c, method)(url).status_code == 401, url
    assert c.post("/api/admin/styles", json={"style_name": "X"}).status_code == 401


def test_login_wrong_password_and_correct():
    c = new_client(tmpdir(), login=False)
    assert c.post("/api/admin/login", json={"username": ADMIN_USER, "password": "nope"}).status_code == 401
    assert c.post("/api/admin/login", json={"username": "other", "password": ADMIN_PASS}).status_code == 401
    r = c.post("/api/admin/login", json={"username": ADMIN_USER, "password": ADMIN_PASS})
    assert r.status_code == 200 and r.json()["username"] == ADMIN_USER
    assert c.get("/api/admin/me").status_code == 200
    c.post("/api/admin/logout")
    assert c.get("/api/admin/me").status_code == 401


def test_login_lockout_after_repeated_failures():
    c = new_client(tmpdir(), login=False)
    for _ in range(5):
        c.post("/api/admin/login", json={"username": ADMIN_USER, "password": "bad"})
    r = c.post("/api/admin/login", json={"username": ADMIN_USER, "password": ADMIN_PASS})
    assert r.status_code == 429


def test_forged_cookie_rejected_and_csrf_header_required():
    c = new_client(tmpdir())
    c.headers.pop("X-Requested-With", None)
    assert c.post("/api/admin/styles", json={"style_name": "NOHDR"}).status_code == 403
    c.headers.update(HDR)
    assert c.post("/api/admin/styles", json={"style_name": "WITHHDR"}).status_code == 201
    c.cookies.clear()
    c.cookies.set("sms_session", "abc.def") if hasattr(c.cookies, "set") else c.cookies.update({"sms_session": "abc.def"})
    assert c.get("/api/admin/styles").status_code == 401


# ------------------------------------------------------------------ CRUD
def test_crud_over_http_and_persistence_after_restart():
    tmp = tmpdir()
    c = new_client(tmp)
    r = c.post("/api/admin/styles", json=STYLE)
    assert r.status_code == 201
    sid = r.json()["id"]
    assert r.json()["order_qty"] == 10000 and r.json()["smv"] == 12.5
    assert c.get(f"/api/admin/styles/{sid}").json()["buyer"] == "Test Buyer"
    r = c.put(f"/api/admin/styles/{sid}", json={"buyer": "Changed", "hourly_output": ""})
    assert r.status_code == 200 and r.json()["buyer"] == "Changed" and r.json()["hourly_output"] is None
    # "restart": brand-new app on the same files
    c2 = new_client(tmp)
    got = c2.get(f"/api/admin/styles/{sid}").json()
    assert got["buyer"] == "Changed" and got["style_name"] == "ABC-100" and got["order_qty"] == 10000
    assert c2.delete(f"/api/admin/styles/{sid}").status_code == 200
    assert c2.get(f"/api/admin/styles/{sid}").status_code == 404
    assert c2.get("/api/admin/styles").json()["total"] == 0


def test_validation_and_duplicate_responses():
    c = new_client(tmpdir())
    r = c.post("/api/admin/styles", json={"style_name": "", "order_qty": "x"})
    assert r.status_code == 422 and "order_qty" in r.json()["detail"]["errors"]
    assert c.post("/api/admin/styles", json={"style_name": "DUP-1"}).status_code == 201
    r = c.post("/api/admin/styles", json={"style_name": "dup 1"})
    assert r.status_code == 409 and r.json()["detail"]["existing"]["style_name"] == "DUP-1"
    assert c.put("/api/admin/styles/999", json={"buyer": "x"}).status_code == 404


def test_list_search_stats_duplicates_endpoints():
    c = new_client(tmpdir())
    for n, b in [("AA-1", "Acme"), ("BB-2", "Zed"), ("CC-3", "Acme")]:
        c.post("/api/admin/styles", json={"style_name": n, "buyer": b, "order_qty": 100})
    r = c.get("/api/admin/styles", params={"q": "acme"}).json()
    assert r["total"] == 2
    s = c.get("/api/admin/stats").json()
    assert s["total_styles"] == 3 and s["total_order_qty"] == 300 and s["buyer_count"] == 2
    assert c.get("/api/admin/duplicates").json()["groups"] == []
    t = c.post("/api/admin/targets", json={"hourly_output": 130}).json()
    assert t == {"daily_target": 1040, "monthly_target": 27040}


# ---------------------------------------------------------------- images
def test_image_upload_replace_remove_and_validation():
    tmp = tmpdir()
    c = new_client(tmp)
    sid = c.post("/api/admin/styles", json={"style_name": "IMG-1"}).json()["id"]
    r = c.post(f"/api/admin/styles/{sid}/image", files={"file": ("shirt.png", _png(), "image/png")})
    assert r.status_code == 200 and r.json()["image_url"].startswith("/uploads/")
    url = r.json()["image_url"]
    assert c.get(url).status_code == 200
    r2 = c.post(f"/api/admin/styles/{sid}/image", files={"file": ("b.png", _png(color=(1, 2, 3)), "image/png")})
    assert r2.json()["image_url"] != url and c.get(url).status_code == 404   # old file removed
    bad = c.post(f"/api/admin/styles/{sid}/image", files={"file": ("x.png", b"<html>not an image</html>", "image/png")})
    assert bad.status_code == 422
    assert c.delete(f"/api/admin/styles/{sid}/image").json()["image_url"] is None
    assert c.post("/api/admin/styles/999/image", files={"file": ("a.png", _png(), "image/png")}).status_code == 404


def test_deleting_style_deletes_its_image_file():
    tmp = tmpdir()
    c = new_client(tmp)
    sid = c.post("/api/admin/styles", json={"style_name": "IMG-2"}).json()["id"]
    c.post(f"/api/admin/styles/{sid}/image", files={"file": ("s.png", _png(), "image/png")})
    uploads = Path(tmp) / "uploads"
    assert len(list(uploads.glob("*.jpg"))) == 1
    c.delete(f"/api/admin/styles/{sid}")
    assert list(uploads.glob("*.jpg")) == []


# ----------------------------------------------------------------- Excel
def test_excel_export_import_over_http():
    c = new_client(tmpdir())
    c.post("/api/admin/styles", json=STYLE)
    c.post("/api/admin/styles", json={"style_name": "SECOND", "buyer": "B"})
    exp = c.get("/api/admin/export")
    assert exp.status_code == 200 and "spreadsheetml" in exp.headers["content-type"]
    assert "attachment" in exp.headers["content-disposition"]
    ws = load_workbook(io.BytesIO(exp.content))["Styles"]
    assert ws.max_row == 3 and ws["A2"].value == "ABC-100"
    assert c.get("/api/admin/template").status_code == 200
    # import the export into a fresh app
    c2 = new_client(tmpdir())
    r = c2.post("/api/admin/import", params={"mode": "skip"}, files={"file": ("x.xlsx", exp.content, "application/octet-stream")})
    assert r.status_code == 200 and r.json()["created"] == 2
    r = c2.post("/api/admin/import", params={"mode": "skip"}, files={"file": ("x.xlsx", exp.content, "application/octet-stream")})
    assert r.json()["created"] == 0 and r.json()["skipped"] == 2
    assert c2.get("/api/admin/styles").json()["total"] == 2
    bad = c2.post("/api/admin/import", files={"file": ("x.xlsx", b"junk", "application/octet-stream")})
    assert bad.status_code == 422


# --------------------------------------------------------------- chatbot
def test_public_chatbot_returns_exact_database_record():
    c = new_client(tmpdir())
    c.post("/api/admin/styles", json=STYLE)
    c.cookies.clear()                                   # the chatbot needs no login
    r = c.post("/api/chat", json={"message": "abc 100"})
    assert r.status_code == 200
    card = r.json()["styles"][0]
    assert card["style_name"] == "ABC-100" and card["hourly_output"] == 120 and card["buyer"] == "Test Buyer"
    assert card["order_qty"] == 10000 and card["balance_qty"] == 4000 and card["smv"] == 12.5
    assert c.post("/api/chat", json={"message": "NOPE-999"}).json()["type"] == "not_found"
    s = c.post("/api/chat/summary", json={"style_id": card["id"]}).json()
    assert "ABC-100" in s["summary"] and s["source"] == "template"
    assert c.post("/api/chat/summary", json={"style_id": 999}).status_code == 404
    assert c.get("/api/styles/suggest", params={"q": "abc"}).json()["items"][0]["style_name"] == "ABC-100"
    assert c.get("/api/ai/status").json()["enabled"] is False


def test_public_cannot_modify():
    c = new_client(tmpdir())
    c.cookies.clear()
    assert c.post("/api/admin/styles", json={"style_name": "HACK"}).status_code == 401
    assert c.put("/api/admin/styles/1", json={"buyer": "x"}).status_code == 401
    assert c.delete("/api/admin/styles/1").status_code == 401
    assert c.delete("/api/admin/samples").status_code == 401
