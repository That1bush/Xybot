from getpass import getpass
from werkzeug.security import generate_password_hash
import sqlite3
from pathlib import Path
import re

db_path = Path(__file__).resolve().parent / "instance" / "xybot.sqlite3"
if not db_path.exists():
    print("Run app.py once first so the database is created.")
    raise SystemExit(1)

username = input("Owner username: ").strip()
email = input("Owner email: ").strip().lower()
password = getpass("Owner password (10+ characters): ")
if not re.fullmatch(r"[A-Za-z0-9_]{3,24}", username):
    print("Username must be 3–24 letters, numbers or underscores.")
    raise SystemExit(1)
if len(password) < 10:
    print("Password must be at least 10 characters.")
    raise SystemExit(1)

conn = sqlite3.connect(db_path)
try:
    conn.execute(
        "INSERT INTO users(username,email,password_hash,role,badges,created_at) VALUES (?,?,?,?,?,datetime('now'))",
        (username, email, generate_password_hash(password), "owner", '["owner","staff","developer"]')
    )
    conn.commit()
    print("Owner account created. Sign in through the website.")
except sqlite3.IntegrityError:
    print("That username or email is already registered.")
finally:
    conn.close()
