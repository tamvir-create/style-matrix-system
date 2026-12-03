"""Download Tailwind CSS once, so the app works fully offline afterwards.

Safe to run many times. If the download fails (no internet), the app still works:
the pages fall back to the Tailwind CDN whenever the PC is online.
"""
import sys
import urllib.request
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "frontend" / "static" / "vendor" / "tailwind.js"
URL = "https://cdn.tailwindcss.com/3.4.17"


def main():
    if TARGET.exists() and TARGET.stat().st_size > 50_000:
        print("Tailwind CSS is already saved locally.")
        return 0
    print("Downloading Tailwind CSS (one time, about 400 KB)...")
    try:
        with urllib.request.urlopen(URL, timeout=30) as response:
            data = response.read()
        if len(data) < 50_000:
            raise ValueError("download looks incomplete")
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        TARGET.write_bytes(data)
        print(f"Saved to {TARGET}")
    except Exception as exc:  # noqa: BLE001 - any failure is non-fatal
        print(f"Could not download Tailwind ({exc}).")
        print("This is OK: the pages will load it from the CDN while the PC is online.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
