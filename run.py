"""Start the Style Matrix System:  python run.py"""
import threading
import time
import webbrowser

import uvicorn

from app.config import load_settings
from app.main import create_app


def main():
    settings = load_settings()
    app = create_app(settings)
    shown_host = "localhost" if settings.host in ("127.0.0.1", "0.0.0.0") else settings.host
    url = f"http://{shown_host}:{settings.port}"
    print("=" * 60)
    print("  Style Matrix System")
    print(f"  Chatbot : {url}/")
    print(f"  Admin   : {url}/admin   (user: {settings.admin_username})")
    print("  Stop    : press Ctrl+C in this window")
    print("=" * 60)
    if settings.open_browser:
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(url)), daemon=True).start()
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
