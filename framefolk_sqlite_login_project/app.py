from flask import Flask, request, jsonify, session, render_template
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3, os, re

app = Flask(__name__)
app.secret_key = os.environ.get("FRAMEFOLK_SECRET_KEY", "change-this-secret-before-deployment")
DB_PATH = os.environ.get("FRAMEFOLK_DB", "framefolk.db")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.execute("""
          CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user','employer')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
          )
        """)

def public_user(row):
    return {"id": row["id"], "username": row["username"], "email": row["email"], "role": row["role"]}

@app.get("/")
def home():
    return render_template("index.html")

@app.post("/api/register")
def register():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lstrip("@")
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    role = data.get("role", "user")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", username):
        return jsonify(error="Username must be 3–30 characters (letters, numbers, dot, underscore or hyphen)."), 400
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify(error="Enter a valid email address."), 400
    if len(password) < 8:
        return jsonify(error="Password must be at least 8 characters."), 400
    if role not in ("user", "employer"):
        return jsonify(error="Invalid account type."), 400
    try:
        with db() as conn:
            cur = conn.execute("INSERT INTO users(username,email,password_hash,role) VALUES(?,?,?,?)",
                (username, email, generate_password_hash(password), role))
            row = conn.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
    except sqlite3.IntegrityError:
        return jsonify(error="That username or email is already registered."), 409
    session["user_id"] = row["id"]
    return jsonify(user=public_user(row)), 201

@app.post("/api/login")
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lstrip("@")
    password = str(data.get("password", ""))
    role = data.get("role", "user")
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE username=? COLLATE NOCASE AND role=?", (username, role)).fetchone()
    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify(error="Incorrect username, password or account type."), 401
    session.clear()
    session["user_id"] = row["id"]
    return jsonify(user=public_user(row))

@app.get("/api/me")
def me():
    uid = session.get("user_id")
    if not uid:
        return jsonify(user=None), 200
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return jsonify(user=public_user(row) if row else None)

@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)
