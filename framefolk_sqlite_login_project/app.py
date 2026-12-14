import os
import re
from datetime import date
from urllib.parse import quote

import requests
from flask import Flask, jsonify, render_template, request, session

app = Flask(__name__)
app.secret_key = os.environ.get("FRAMEFOLK_SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("FRAMEFOLK_SECRET_KEY environment variable is required")

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

def configured():
    return bool(SUPABASE_URL and SUPABASE_KEY)

def sb_headers(access_token=None, prefer=None):
    h = {"apikey": SUPABASE_KEY, "Content-Type": "application/json"}
    if access_token:
        h["Authorization"] = f"Bearer {access_token}"
    if prefer:
        h["Prefer"] = prefer
    return h

def sb_error(resp):
    try:
        body = resp.json()
        return body.get("msg") or body.get("message") or body.get("error_description") or body.get("error") or str(body)
    except Exception:
        return resp.text[:500] or f"Supabase returned HTTP {resp.status_code}"

def current_user():
    return session.get("user")

def require_login():
    user = current_user()
    token = session.get("access_token")
    if not user or not token:
        return None, (jsonify(error="Please sign in first."), 401)
    return (user, token), None

@app.get("/")
def home():
    return render_template("index.html")

@app.get("/health")
def health():
    return jsonify(ok=True, supabase_configured=configured())

@app.post("/api/register")
def register():
    if not configured():
        return jsonify(error="Supabase is not configured. Check SUPABASE_URL and SUPABASE_KEY in Cloud Run."), 503
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    account_type = data.get("account_type", "creator")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify(error="Enter a valid email address."), 400
    if len(password) < 8:
        return jsonify(error="Password must be at least 8 characters."), 400
    if account_type not in ("creator", "employer"):
        return jsonify(error="Invalid account type."), 400
    try:
        resp = requests.post(
            f"{SUPABASE_URL}/auth/v1/signup",
            headers=sb_headers(),
            json={"email": email, "password": password, "data": {"account_type": account_type}},
            timeout=20,
        )
        if not resp.ok:
            return jsonify(error=sb_error(resp)), resp.status_code
        payload = resp.json()
        user = payload.get("user") or {}
        auth_session = payload.get("session") or payload
        access_token = auth_session.get("access_token")
        if access_token:
            session["access_token"] = access_token
            session["refresh_token"] = auth_session.get("refresh_token")
            session["user"] = {"id": user.get("id"), "email": user.get("email"), "account_type": account_type}
            return jsonify(user=session["user"], email_confirmation_required=False), 201
        return jsonify(message="Account created. Check your email to confirm it, then sign in.", email_confirmation_required=True), 201
    except requests.RequestException as e:
        return jsonify(error=f"Could not reach Supabase Auth: {e}"), 502

@app.post("/api/login")
def login():
    if not configured():
        return jsonify(error="Supabase is not configured. Check Cloud Run environment variables."), 503
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    try:
        resp = requests.post(
            f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
            headers=sb_headers(),
            json={"email": email, "password": password},
            timeout=20,
        )
        if not resp.ok:
            return jsonify(error=sb_error(resp)), resp.status_code
        payload = resp.json()
        user = payload.get("user") or {}
        metadata = user.get("user_metadata") or {}
        session.clear()
        session["access_token"] = payload.get("access_token")
        session["refresh_token"] = payload.get("refresh_token")
        session["user"] = {
            "id": user.get("id"),
            "email": user.get("email"),
            "account_type": metadata.get("account_type", "creator"),
        }
        return jsonify(user=session["user"])
    except requests.RequestException as e:
        return jsonify(error=f"Could not reach Supabase Auth: {e}"), 502

@app.post("/api/logout")
def logout():
    token = session.get("access_token")
    if token and configured():
        try:
            requests.post(f"{SUPABASE_URL}/auth/v1/logout", headers=sb_headers(token), timeout=10)
        except requests.RequestException:
            pass
    session.clear()
    return jsonify(ok=True)

@app.get("/api/me")
def me():
    return jsonify(user=current_user())

PROFILE_COLUMNS = {
    "username", "full_name", "age", "email", "phone", "role", "experience",
    "location", "instagram", "portfolio_url", "google_drive_url", "bio",
    "profile_image_url", "availability", "available_from", "booking_duration"
}

def profile_payload(data, user):
    out = {k: data.get(k) for k in PROFILE_COLUMNS if k in data}
    out["user_id"] = user["id"]
    if "age" in out and out["age"] not in (None, ""):
        try:
            out["age"] = int(out["age"])
        except (TypeError, ValueError):
            raise ValueError("Age must be a whole number.")
    elif out.get("age") == "":
        out["age"] = None
    if out.get("available_from") == "":
        out["available_from"] = None
    if not out.get("username") or not out.get("full_name") or not out.get("role"):
        raise ValueError("Username, full name and work profile are required.")
    return out

@app.get("/api/profiles")
def list_profiles():
    pair, err = require_login()
    if err:
        return err
    user, token = pair
    if not configured():
        return jsonify(error="Supabase is not configured."), 503
    try:
        resp = requests.get(
            f"{SUPABASE_URL}/rest/v1/profiles",
            headers=sb_headers(token),
            params={"select": "*", "order": "created_at.desc"},
            timeout=20,
        )
        if not resp.ok:
            return jsonify(error=sb_error(resp)), resp.status_code
        return jsonify(profiles=resp.json())
    except requests.RequestException as e:
        return jsonify(error=f"Could not reach Supabase Database: {e}"), 502

@app.post("/api/profiles")
def save_profile():
    pair, err = require_login()
    if err:
        return err
    user, token = pair
    if user.get("account_type") != "creator":
        return jsonify(error="Only creator accounts can create or edit creator profiles."), 403
    if not configured():
        return jsonify(error="Supabase is not configured."), 503
    try:
        data = profile_payload(request.get_json(silent=True) or {}, user)
        headers = sb_headers(token)
        check = requests.get(
            f"{SUPABASE_URL}/rest/v1/profiles",
            headers=headers,
            params={"select": "id", "user_id": f"eq.{user['id']}", "limit": "1"},
            timeout=20,
        )
        if not check.ok:
            return jsonify(error="Could not check your existing profile: " + sb_error(check)), check.status_code
        existing = check.json()
        if existing:
            resp = requests.patch(
                f"{SUPABASE_URL}/rest/v1/profiles",
                headers=sb_headers(token, "return=representation"),
                params={"user_id": f"eq.{user['id']}"},
                json=data,
                timeout=20,
            )
        else:
            resp = requests.post(
                f"{SUPABASE_URL}/rest/v1/profiles",
                headers=sb_headers(token, "return=representation"),
                json=data,
                timeout=20,
            )
        if not resp.ok:
            return jsonify(error=sb_error(resp)), resp.status_code
        rows = resp.json()
        return jsonify(profile=(rows[0] if rows else data)), 200
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except requests.RequestException as e:
        return jsonify(error=f"Could not reach Supabase Database: {e}"), 502

@app.get("/api/my-profile")
def my_profile():
    pair, err = require_login()
    if err:
        return err
    user, token = pair
    try:
        resp = requests.get(
            f"{SUPABASE_URL}/rest/v1/profiles",
            headers=sb_headers(token),
            params={"select": "*", "user_id": f"eq.{user['id']}", "limit": "1"},
            timeout=20,
        )
        if not resp.ok:
            return jsonify(error=sb_error(resp)), resp.status_code
        rows = resp.json()
        return jsonify(profile=rows[0] if rows else None)
    except requests.RequestException as e:
        return jsonify(error=f"Could not reach Supabase Database: {e}"), 502

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
