import os
import re
import json
import uuid
import sqlite3
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, send_file, g
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
UPLOAD_DIR = INSTANCE_DIR / "uploads"
DB_PATH = INSTANCE_DIR / "xybot.sqlite3"
INSTANCE_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("XYBOT_SECRET_KEY", "change-this-before-public-launch")
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
# Set COOKIE_SECURE=1 when serving the site over HTTPS.
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "0") == "1"

ALLOWED_CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".json", ".txt", ".md", ".yml",
    ".yaml", ".toml", ".html", ".css", ".sh", ".bat", ".sql", ".xml",
    ".ini", ".cfg", ".env.example"
}
MAX_CODE_FILES = 40
MAX_CODE_FILE_BYTES = 300_000
MAX_TOTAL_CODE_BYTES = 2_000_000
MAX_ZIP_BYTES = 20 * 1024 * 1024
CATEGORIES = [
    "Moderation", "Tickets", "Utility", "Welcome & Goodbye", "Logging",
    "Economy", "Giveaways", "Fun & Games", "Music", "All-in-One", "Other"
]
FORUM_CATEGORIES = [
    "General", "Help & Support", "Bot Development", "Showcase",
    "Suggestions", "Announcements", "Recruitment"
]
BADGE_LABELS = {
    "verified": "Verified",
    "developer": "Developer",
    "staff": "Staff",
    "admin": "Administrator",
    "owner": "Owner",
    "contributor": "Contributor",
    "Dax": "Dax"
}

def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        bio TEXT NOT NULL DEFAULT '',
        role TEXT NOT NULL DEFAULT 'member',
        badges TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS templates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        category TEXT NOT NULL,
        language TEXT NOT NULL,
        instructions TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        review_note TEXT NOT NULL DEFAULT '',
        zip_disk_name TEXT,
        zip_original_name TEXT,
        downloads INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS template_files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        template_id INTEGER NOT NULL,
        file_path TEXT NOT NULL,
        content TEXT NOT NULL,
        FOREIGN KEY(template_id) REFERENCES templates(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS forum_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS forum_replies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(post_id) REFERENCES forum_posts(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS favourites (
        user_id INTEGER NOT NULL,
        template_id INTEGER NOT NULL,
        PRIMARY KEY(user_id, template_id),
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY(template_id) REFERENCES templates(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        template_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
        body TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(template_id, user_id),
        FOREIGN KEY(template_id) REFERENCES templates(id) ON DELETE CASCADE,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)
    conn.commit()
    conn.close()

def get_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return get_db().execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()

def is_staff(user=None):
    user = user or get_user()
    return bool(user and user["role"] in ("staff", "admin", "owner"))

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not get_user():
            flash("Please sign in to continue.", "info")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapped

def staff_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not is_staff():
            abort(403)
        return fn(*args, **kwargs)
    return wrapped

@app.context_processor
def inject_globals():
    return {
        "current_user": get_user(),
        "is_staff": is_staff,
        "badge_labels": BADGE_LABELS,
        "year": datetime.now().year
    }

@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response

@app.route("/")
def home():
    conn = get_db()
    featured = conn.execute("""
        SELECT t.*, u.username FROM templates t JOIN users u ON u.id=t.user_id
        WHERE t.status='approved' ORDER BY t.downloads DESC, t.created_at DESC LIMIT 6
    """).fetchall()
    latest = conn.execute("""
        SELECT t.*, u.username FROM templates t JOIN users u ON u.id=t.user_id
        WHERE t.status='approved' ORDER BY t.created_at DESC LIMIT 6
    """).fetchall()
    return render_template("home.html", featured=featured, latest=latest)

@app.route("/explore")
def explore():
    q = request.args.get("q", "").strip()[:80]
    category = request.args.get("category", "").strip()
    language = request.args.get("language", "").strip()
    sort = request.args.get("sort", "newest")
    order = {
        "newest": "t.created_at DESC",
        "popular": "t.downloads DESC, t.created_at DESC",
        "updated": "t.updated_at DESC",
        "name": "t.title COLLATE NOCASE ASC"
    }.get(sort, "t.created_at DESC")
    sql = """SELECT t.*, u.username FROM templates t JOIN users u ON u.id=t.user_id
             WHERE t.status='approved'"""
    params = []
    if q:
        sql += " AND (t.title LIKE ? OR t.description LIKE ? OR t.language LIKE ?)"
        params += [f"%{q}%", f"%{q}%", f"%{q}%"]
    if category in CATEGORIES:
        sql += " AND t.category=?"
        params.append(category)
    if language:
        sql += " AND t.language=?"
        params.append(language)
    sql += f" ORDER BY {order} LIMIT 100"
    templates = get_db().execute(sql, params).fetchall()
    languages = [r["language"] for r in get_db().execute(
        "SELECT DISTINCT language FROM templates WHERE status='approved' ORDER BY language"
    ).fetchall()]
    return render_template("explore.html", templates=templates, q=q, category=category,
                           language=language, sort=sort, categories=CATEGORIES, languages=languages)

@app.route("/template/<int:template_id>")
def template_detail(template_id):
    conn = get_db()
    template = conn.execute("""
        SELECT t.*, u.username, u.id AS creator_id, u.badges
        FROM templates t JOIN users u ON u.id=t.user_id WHERE t.id=?
    """, (template_id,)).fetchone()
    if not template:
        abort(404)
    user = get_user()
    if template["status"] != "approved" and not (user and (user["id"] == template["user_id"] or is_staff(user))):
        abort(404)
    code_files = conn.execute(
        "SELECT file_path, content FROM template_files WHERE template_id=? ORDER BY file_path",
        (template_id,)
    ).fetchall()
    reviews = conn.execute("""
        SELECT r.*, u.username FROM reviews r JOIN users u ON u.id=r.user_id
        WHERE r.template_id=? ORDER BY r.created_at DESC
    """, (template_id,)).fetchall()
    average = conn.execute("SELECT AVG(rating) AS avg FROM reviews WHERE template_id=?", (template_id,)).fetchone()["avg"]
    favourited = False
    if user:
        favourited = bool(conn.execute("SELECT 1 FROM favourites WHERE user_id=? AND template_id=?",
                                       (user["id"], template_id)).fetchone())
    return render_template("template_detail.html", template=template, code_files=code_files,
                           reviews=reviews, average=average, favourited=favourited)

def safe_relative_path(raw):
    raw = raw.replace("\\", "/").strip()
    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        return None
    if len(parts) > 6:
        return None
    cleaned = []
    for part in parts:
        part = re.sub(r"[^A-Za-z0-9._ -]", "_", part).strip(" .")
        if not part:
            return None
        cleaned.append(part[:80])
    result = "/".join(cleaned)
    suffix = Path(cleaned[-1]).suffix.lower()
    if suffix not in ALLOWED_CODE_EXTENSIONS:
        return None
    if cleaned[-1].lower() in {".env", "config.json", "secrets.json"}:
        return None
    return result

@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:90]
        description = request.form.get("description", "").strip()[:1500]
        category = request.form.get("category", "")
        language = request.form.get("language", "").strip()[:40]
        instructions = request.form.get("instructions", "").strip()[:8000]
        paths = request.form.getlist("file_path[]")
        contents = request.form.getlist("file_content[]")
        if not title or not description or category not in CATEGORIES or not language or not instructions:
            flash("Please complete all required template details.", "error")
            return render_template("upload.html", categories=CATEGORIES, form=request.form)
        if len(paths) != len(contents) or not paths:
            flash("Source code is required. Add at least one code file.", "error")
            return render_template("upload.html", categories=CATEGORIES, form=request.form)
        if len(paths) > MAX_CODE_FILES:
            flash(f"You can submit up to {MAX_CODE_FILES} source files.", "error")
            return render_template("upload.html", categories=CATEGORIES, form=request.form)
        code_total = 0
        valid_files = []
        seen = set()
        for raw_path, content in zip(paths, contents):
            safe_path = safe_relative_path(raw_path)
            if not safe_path or safe_path.lower() in seen:
                flash("A source file has an invalid, unsupported or duplicate filename.", "error")
                return render_template("upload.html", categories=CATEGORIES, form=request.form)
            if not content.strip():
                flash(f"{safe_path} is empty. Remove it or add its code.", "error")
                return render_template("upload.html", categories=CATEGORIES, form=request.form)
            encoded = content.encode("utf-8")
            if len(encoded) > MAX_CODE_FILE_BYTES:
                flash(f"{safe_path} is too large.", "error")
                return render_template("upload.html", categories=CATEGORIES, form=request.form)
            code_total += len(encoded)
            seen.add(safe_path.lower())
            valid_files.append((safe_path, content))
        if code_total > MAX_TOTAL_CODE_BYTES:
            flash("Combined source code is too large (maximum 2 MB).", "error")
            return render_template("upload.html", categories=CATEGORIES, form=request.form)

        zip_file = request.files.get("zip_file")
        zip_disk_name = None
        zip_original_name = None
        if zip_file and zip_file.filename:
            original = secure_filename(zip_file.filename)
            if not original.lower().endswith(".zip"):
                flash("Optional download must be a ZIP file.", "error")
                return render_template("upload.html", categories=CATEGORIES, form=request.form)
            raw = zip_file.read(MAX_ZIP_BYTES + 1)
            if len(raw) > MAX_ZIP_BYTES:
                flash("ZIP exceeds the 20 MB upload limit.", "error")
                return render_template("upload.html", categories=CATEGORIES, form=request.form)
            # Do not extract archives on the server. Staff review the file before publication.
            try:
                import zipfile, io
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    if len(archive.infolist()) > 500:
                        raise ValueError()
                    for member in archive.infolist():
                        name = member.filename.replace("\\", "/")
                        if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
                            raise ValueError()
                        if member.file_size > 10 * 1024 * 1024:
                            raise ValueError()
            except Exception:
                flash("The ZIP is invalid or contains unsafe archive paths/files.", "error")
                return render_template("upload.html", categories=CATEGORIES, form=request.form)
            zip_disk_name = uuid.uuid4().hex + ".zip"
            zip_original_name = original
            (UPLOAD_DIR / zip_disk_name).write_bytes(raw)

        conn = get_db()
        cur = conn.execute("""
            INSERT INTO templates (user_id,title,description,category,language,instructions,
                status,zip_disk_name,zip_original_name,created_at,updated_at)
            VALUES (?,?,?,?,?,?,'pending',?,?,?,?)
        """, (get_user()["id"], title, description, category, language, instructions,
              zip_disk_name, zip_original_name, utcnow(), utcnow()))
        template_id = cur.lastrowid
        conn.executemany("INSERT INTO template_files (template_id,file_path,content) VALUES (?,?,?)",
                         [(template_id, p, c) for p, c in valid_files])
        conn.commit()
        flash("Your template has been submitted for staff review.", "success")
        return redirect(url_for("dashboard"))
    return render_template("upload.html", categories=CATEGORIES, form={})

@app.route("/template/<int:template_id>/download")
@login_required
def download_zip(template_id):
    template = get_db().execute("SELECT * FROM templates WHERE id=? AND status='approved'",
                                (template_id,)).fetchone()
    if not template or not template["zip_disk_name"]:
        abort(404)
    path = UPLOAD_DIR / template["zip_disk_name"]
    if not path.is_file():
        abort(404)
    get_db().execute("UPDATE templates SET downloads=downloads+1 WHERE id=?", (template_id,))
    get_db().commit()
    return send_file(path, as_attachment=True, download_name=template["zip_original_name"] or "xybot-template.zip")

@app.route("/template/<int:template_id>/favourite", methods=["POST"])
@login_required
def favourite(template_id):
    conn = get_db()
    exists = conn.execute("SELECT 1 FROM favourites WHERE user_id=? AND template_id=?",
                          (get_user()["id"], template_id)).fetchone()
    if exists:
        conn.execute("DELETE FROM favourites WHERE user_id=? AND template_id=?", (get_user()["id"], template_id))
    else:
        conn.execute("INSERT OR IGNORE INTO favourites(user_id,template_id) VALUES (?,?)",
                     (get_user()["id"], template_id))
    conn.commit()
    return redirect(url_for("template_detail", template_id=template_id))

@app.route("/template/<int:template_id>/review", methods=["POST"])
@login_required
def review(template_id):
    conn = get_db()
    template = conn.execute("SELECT id FROM templates WHERE id=? AND status='approved'", (template_id,)).fetchone()
    if not template:
        abort(404)
    try:
        rating = int(request.form.get("rating", "5"))
    except ValueError:
        rating = 0
    body = request.form.get("body", "").strip()[:1000]
    if rating not in range(1, 6) or not body:
        flash("Please provide a rating and review.", "error")
    else:
        conn.execute("""INSERT INTO reviews(template_id,user_id,rating,body,created_at)
            VALUES (?,?,?,?,?) ON CONFLICT(template_id,user_id)
            DO UPDATE SET rating=excluded.rating,body=excluded.body,created_at=excluded.created_at""",
            (template_id, get_user()["id"], rating, body, utcnow()))
        conn.commit()
        flash("Review saved.", "success")
    return redirect(url_for("template_detail", template_id=template_id))

@app.route("/dashboard")
@login_required
def dashboard():
    user = get_user()
    templates = get_db().execute("SELECT * FROM templates WHERE user_id=? ORDER BY created_at DESC",
                                 (user["id"],)).fetchall()
    return render_template("dashboard.html", templates=templates)

@app.route("/profile/<username>")
def profile(username):
    user = get_db().execute("SELECT * FROM users WHERE username=? COLLATE NOCASE", (username,)).fetchone()
    if not user:
        abort(404)
    templates = get_db().execute("SELECT * FROM templates WHERE user_id=? AND status='approved' ORDER BY created_at DESC",
                                 (user["id"],)).fetchall()
    post_count = get_db().execute("SELECT COUNT(*) AS n FROM forum_posts WHERE user_id=?", (user["id"],)).fetchone()["n"]
    badges = json.loads(user["badges"] or "[]")
    return render_template("profile.html", profile_user=user, templates=templates, badges=badges, post_count=post_count)

@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        bio = request.form.get("bio", "").strip()[:300]
        get_db().execute("UPDATE users SET bio=? WHERE id=?", (bio, get_user()["id"]))
        get_db().commit()
        flash("Profile updated.", "success")
        return redirect(url_for("settings"))
    return render_template("settings.html")

@app.route("/forum")
def forum():
    posts = get_db().execute("""
        SELECT p.*, u.username, COUNT(r.id) AS replies
        FROM forum_posts p JOIN users u ON u.id=p.user_id
        LEFT JOIN forum_replies r ON r.post_id=p.id
        GROUP BY p.id ORDER BY p.created_at DESC LIMIT 100
    """).fetchall()
    return render_template("forum.html", posts=posts, categories=FORUM_CATEGORIES)

@app.route("/forum/new", methods=["GET", "POST"])
@login_required
def forum_new():
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:120]
        category = request.form.get("category", "")
        body = request.form.get("body", "").strip()[:8000]
        if not title or not body or category not in FORUM_CATEGORIES:
            flash("Complete all discussion fields.", "error")
        elif category == "Announcements" and not is_staff():
            abort(403)
        else:
            cur = get_db().execute("INSERT INTO forum_posts(user_id,title,category,body,created_at) VALUES (?,?,?,?,?)",
                                   (get_user()["id"], title, category, body, utcnow()))
            get_db().commit()
            return redirect(url_for("forum_post", post_id=cur.lastrowid))
    return render_template("forum_new.html", categories=FORUM_CATEGORIES)

@app.route("/forum/<int:post_id>", methods=["GET", "POST"])
def forum_post(post_id):
    conn = get_db()
    post = conn.execute("SELECT p.*,u.username,u.badges FROM forum_posts p JOIN users u ON u.id=p.user_id WHERE p.id=?",
                        (post_id,)).fetchone()
    if not post:
        abort(404)
    if request.method == "POST":
        if not get_user():
            return redirect(url_for("login"))
        body = request.form.get("body", "").strip()[:5000]
        if body:
            conn.execute("INSERT INTO forum_replies(post_id,user_id,body,created_at) VALUES (?,?,?,?)",
                         (post_id, get_user()["id"], body, utcnow()))
            conn.commit()
            return redirect(url_for("forum_post", post_id=post_id))
    replies = conn.execute("SELECT r.*,u.username,u.badges FROM forum_replies r JOIN users u ON u.id=r.user_id WHERE r.post_id=? ORDER BY r.created_at",
                           (post_id,)).fetchall()
    return render_template("forum_post.html", post=post, replies=replies)

@app.route("/register", methods=["GET", "POST"])
def register():
    if get_user():
        return redirect(url_for("home"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not re.fullmatch(r"[A-Za-z0-9_]{3,24}", username):
            flash("Username must be 3–24 characters: letters, numbers or underscores.", "error")
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 180:
            flash("Enter a valid email address.", "error")
        elif len(password) < 10:
            flash("Password must be at least 10 characters.", "error")
        else:
            try:
                cur = get_db().execute("INSERT INTO users(username,email,password_hash,created_at) VALUES (?,?,?,?)",
                                       (username, email, generate_password_hash(password), utcnow()))
                get_db().commit()
                session.clear()
                session["user_id"] = cur.lastrowid
                flash("Welcome to Xybot!", "success")
                return redirect(url_for("home"))
            except sqlite3.IntegrityError:
                flash("That username or email is already registered.", "error")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if get_user():
        return redirect(url_for("home"))
    if request.method == "POST":
        identity = request.form.get("identity", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username=? COLLATE NOCASE OR email=? COLLATE NOCASE",
                                (identity, identity)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            flash("Signed in successfully.", "success")
            target = request.args.get("next", "")
            if target.startswith("/") and not target.startswith("//"):
                return redirect(target)
            return redirect(url_for("home"))
        flash("Incorrect username/email or password.", "error")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("home"))

@app.route("/staff")
@login_required
@staff_required
def staff():
    pending = get_db().execute("""
        SELECT t.*,u.username FROM templates t JOIN users u ON u.id=t.user_id
        WHERE t.status='pending' ORDER BY t.created_at ASC
    """).fetchall()
    users = get_db().execute("SELECT id,username,email,role,badges,created_at FROM users ORDER BY created_at DESC LIMIT 100").fetchall()
    return render_template("staff.html", pending=pending, users=users)

@app.route("/staff/template/<int:template_id>", methods=["GET", "POST"])
@login_required
@staff_required
def staff_review(template_id):
    conn = get_db()
    template = conn.execute("SELECT t.*,u.username FROM templates t JOIN users u ON u.id=t.user_id WHERE t.id=?",
                            (template_id,)).fetchone()
    if not template:
        abort(404)
    code_files = conn.execute("SELECT file_path,content FROM template_files WHERE template_id=? ORDER BY file_path",
                              (template_id,)).fetchall()
    if request.method == "POST":
        action = request.form.get("action")
        note = request.form.get("review_note", "").strip()[:1000]
        if action not in ("approved", "rejected", "changes_requested"):
            abort(400)
        conn.execute("UPDATE templates SET status=?,review_note=?,updated_at=? WHERE id=?",
                     (action, note, utcnow(), template_id))
        conn.commit()
        flash("Review decision saved.", "success")
        return redirect(url_for("staff"))
    return render_template("staff_review.html", template=template, code_files=code_files)

@app.route("/staff/user/<int:user_id>/role", methods=["POST"])
@login_required
@staff_required
def assign_role(user_id):
    actor = get_user()
    target = get_db().execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not target:
        abort(404)
    # Only the owner can appoint administrators. Owners cannot be reassigned here.
    requested_role = request.form.get("role", "member")
    if requested_role not in ("member", "staff", "admin"):
        abort(400)
    if target["role"] == "owner":
        abort(403)
    if requested_role == "admin" and actor["role"] != "owner":
        abort(403)
    if actor["role"] == "staff":
        abort(403)
    get_db().execute("UPDATE users SET role=? WHERE id=?", (requested_role, user_id))
    get_db().commit()
    flash("Member permissions updated.", "success")
    return redirect(url_for("staff"))


@app.route("/staff/user/<int:user_id>/badge", methods=["POST"])
@login_required
@staff_required
def assign_badge(user_id):
    badge = request.form.get("badge", "")
    mode = request.form.get("mode", "add")
    if badge not in BADGE_LABELS or badge == "owner":
        abort(400)
    target = get_db().execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not target:
        abort(404)
    badges = set(json.loads(target["badges"] or "[]"))
    if mode == "remove":
        badges.discard(badge)
    else:
        badges.add(badge)
    get_db().execute("UPDATE users SET badges=? WHERE id=?", (json.dumps(sorted(badges)), user_id))
    get_db().commit()
    flash("Profile badges updated.", "success")
    return redirect(url_for("staff"))

@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, message="You don't have permission to view this page."), 403

@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="That page could not be found."), 404

with app.app_context():
    init_db()

if __name__ == "__main__":
    # Local-only by default. Set HOST=0.0.0.0 to allow LAN access.
    app.run(host=os.environ.get("HOST", "127.0.0.1"),
            port=int(os.environ.get("PORT", "5000")),
            debug=os.environ.get("FLASK_DEBUG", "0") == "1")
