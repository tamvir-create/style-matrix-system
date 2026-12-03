"""Shared test helpers: a fresh temporary app, a fake Ollama server, and small utilities."""
import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HDR = {"X-Requested-With": "StyleMatrix"}
ADMIN_USER, ADMIN_PASS = "admin", "Test@Pass-1234"


def env_for(tmp, **extra):
    values = {
        "DB_PATH": str(Path(tmp) / "db.json"), "UPLOAD_DIR": str(Path(tmp) / "uploads"),
        "ADMIN_USERNAME": ADMIN_USER, "ADMIN_PASSWORD": ADMIN_PASS, "SECRET_KEY": "test-secret",
        "SEED_SAMPLE_DATA": "false", "AI_ENABLED": "false", "OLLAMA_HOST": "http://127.0.0.1:9",
    }
    values.update(extra)
    return values


def new_settings(tmp, **extra):
    from app.config import load_settings
    for key, value in env_for(tmp, **extra).items():
        os.environ[key] = value
    return load_settings(env_file=Path(tmp) / "none.env")


def new_context(tmp, **extra):
    from app.main import build_context
    return build_context(new_settings(tmp, **extra))


def new_client(tmp, login=True, **extra):
    from fastapi.testclient import TestClient
    from app.main import create_app
    app = create_app(new_settings(tmp, **extra))
    client = TestClient(app)
    client.headers.update(HDR)
    if login:
        r = client.post("/api/admin/login", json={"username": ADMIN_USER, "password": ADMIN_PASS})
        assert r.status_code == 200, r.text
    return client


def tmpdir():
    return tempfile.mkdtemp(prefix="sms-test-")


STYLE = {"style_name": "ABC-100", "smv": "12.5", "category": "Polo Shirt", "buyer": "Test Buyer",
         "pcd": "2026-12-01", "delivery_date": "2026-12-30", "order_qty": "10,000",
         "fabric_type": "Pique", "hourly_output": "120", "daily_target": "960",
         "monthly_target": "24960", "balance_qty": "4000", "notes": "hello"}


class FakeOllama:
    """Tiny stand-in for the Ollama HTTP API so AI code paths can be tested offline."""

    def __init__(self, models=("qwen3:0.6b",), reply="", fail=False):
        self.models, self.reply, self.fail, self.calls = list(models), reply, fail, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, payload):
                data = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/api/tags":
                    self._send(200, {"models": [{"name": m} for m in outer.models]})
                else:
                    self._send(404, {})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                outer.calls.append(body)
                if outer.fail:
                    self._send(500, {"error": "boom"})
                    return
                reply = outer.reply(body) if callable(outer.reply) else outer.reply
                self._send(200, {"message": {"role": "assistant", "content": reply}})

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
