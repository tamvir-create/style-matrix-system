"""Create a hashed admin password so the plain password is not stored in .env.

Usage:  python scripts/hash_password.py
Then paste the printed line into .env (it replaces the ADMIN_PASSWORD line).
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.security import hash_password  # noqa: E402


def main():
    first = getpass.getpass("New admin password: ")
    if len(first) < 8:
        print("Use at least 8 characters.")
        return 1
    if first != getpass.getpass("Repeat password: "):
        print("The two passwords do not match.")
        return 1
    print("\nPut this line in your .env file:\n")
    print(f"ADMIN_PASSWORD={hash_password(first)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
