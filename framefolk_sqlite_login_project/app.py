import os
import re
import requests
from flask import Flask, request, jsonify, session, render_template

app = Flask(__name__)
app.secret_key = os.environ.get('FRAMEFOLK_SECRET_KEY', 'replace-this-with-a-long-random-secret')
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=bool(os.environ.get('K_SERVICE')), SESSION_COOKIE_SAMESITE='Lax')
SUPABASE_URL = os.environ.get('SUPABASE_URL', '').rstrip('/')
SUPABASE_KEY = os.environ.get('SUPABASE_KEY', '')

PROFILE_FIELDS = {
    'username':'username', 'name':'full_name', 'age':'age', 'role':'work_role',
    'experience':'experience', 'availability':'availability', 'availableFrom':'available_from',
    'bookingDuration':'booking_duration', 'location':'location', 'phone':'phone', 'email':'contact_email',
    'instagram':'instagram', 'portfolio':'portfolio_url', 'drive':'drive_url', 'photos':'photos_url',
    'videos':'videos_url', 'bio':'bio', 'image':'image_url'
}

def configured():
    return bool(SUPABASE_URL and SUPABASE_KEY)

def sb_headers(token=None, prefer=None):
    h = {'apikey': SUPABASE_KEY, 'Content-Type': 'application/json'}
    h['Authorization'] = 'Bearer ' + (token or SUPABASE_KEY)
    if prefer: h['Prefer'] = prefer
    return h

def sb_error(resp):
    try:
        body = resp.json()
        return body.get('msg') or body.get('message') or body.get('error_description') or body.get('error') or str(body)
    except Exception:
        return resp.text[:500] or 'Supabase request failed.'

def require_config():
    if not configured():
        return jsonify(error='Supabase is not configured. Add SUPABASE_URL and SUPABASE_KEY to Cloud Run, then deploy a new revision.'), 503
    return None

def require_user():
    token = session.get('access_token')
    user = session.get('user')
    if not token or not user:
        return None, (jsonify(error='Please sign in first.'), 401)
    return (token, user), None

def auth_user_payload(user):
    meta = user.get('user_metadata') or {}
    return {'id': user.get('id'), 'username': meta.get('username') or user.get('email','').split('@')[0], 'email': user.get('email'), 'role': meta.get('role','user')}

@app.get('/')
def home():
    return render_template('index.html')

@app.get('/health')
def health():
    return jsonify(ok=True, supabase_configured=configured())

@app.post('/api/register')
def register():
    err = require_config()
    if err: return err
    data = request.get_json(silent=True) or {}
    username = str(data.get('username','')).strip().lstrip('@')
    email = str(data.get('email','')).strip().lower()
    password = str(data.get('password',''))
    role = data.get('role','user')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{3,30}', username): return jsonify(error='Username must be 3–30 characters (letters, numbers, dot, underscore or hyphen).'), 400
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email): return jsonify(error='Enter a valid email address.'), 400
    if len(password) < 8: return jsonify(error='Password must be at least 8 characters.'), 400
    if role not in ('user','employer'): return jsonify(error='Invalid account type.'), 400
    try:
        resp = requests.post(f'{SUPABASE_URL}/auth/v1/signup', headers=sb_headers(), json={'email':email,'password':password,'data':{'username':username,'role':role}}, timeout=20)
    except requests.RequestException as e: return jsonify(error=f'Could not reach Supabase: {e}'), 502
    if not resp.ok: return jsonify(error=sb_error(resp)), resp.status_code
    result = resp.json(); user = result.get('user') or result
    if result.get('access_token'):
        session.clear(); session['access_token'] = result['access_token']; session['user'] = auth_user_payload(user)
        return jsonify(user=session['user']), 201
    return jsonify(message='Account created. Check your email to confirm it, then sign in.', confirmation_required=True), 201

@app.post('/api/login')
def login():
    err = require_config()
    if err: return err
    data = request.get_json(silent=True) or {}
    email = str(data.get('email','')).strip().lower(); password = str(data.get('password','')); role = data.get('role','user')
    if not email or not password: return jsonify(error='Enter your email and password.'), 400
    try:
        resp = requests.post(f'{SUPABASE_URL}/auth/v1/token?grant_type=password', headers=sb_headers(), json={'email':email,'password':password}, timeout=20)
    except requests.RequestException as e: return jsonify(error=f'Could not reach Supabase: {e}'), 502
    if not resp.ok: return jsonify(error=sb_error(resp)), resp.status_code
    result = resp.json(); user = result.get('user') or {}; public = auth_user_payload(user)
    if public['role'] != role: return jsonify(error='This account belongs to a different account type. Choose the correct Login as option.'), 403
    session.clear(); session['access_token'] = result['access_token']; session['user'] = public
    return jsonify(user=public)

@app.get('/api/me')
def me():
    return jsonify(user=session.get('user'))

@app.post('/api/logout')
def logout():
    token = session.get('access_token')
    if token and configured():
        try: requests.post(f'{SUPABASE_URL}/auth/v1/logout', headers=sb_headers(token), timeout=10)
        except requests.RequestException: pass
    session.clear(); return jsonify(ok=True)

@app.get('/api/profiles')
def list_profiles():
    err = require_config()
    if err: return err
    auth, failure = require_user()
    if failure: return failure
    token, user = auth
    try: resp = requests.get(f'{SUPABASE_URL}/rest/v1/profiles?select=*&order=created_at.desc', headers=sb_headers(token), timeout=20)
    except requests.RequestException as e: return jsonify(error=f'Could not reach Supabase: {e}'), 502
    if not resp.ok: return jsonify(error=sb_error(resp)), resp.status_code
    rows = resp.json(); result=[]
    reverse = {v:k for k,v in PROFILE_FIELDS.items()}
    for row in rows:
        p={reverse[k]:v for k,v in row.items() if k in reverse}
        p.update({'id':row['id'],'ownerId':row['user_id'],'pending':row.get('pending',True),'skills':[]})
        result.append(p)
    return jsonify(profiles=result)

@app.post('/api/profiles')
def save_profile():
    err = require_config()
    if err: return err
    auth, failure = require_user()
    if failure: return failure
    token, user = auth
    if user.get('role') != 'user': return jsonify(error='Only creator accounts can create or edit creator profiles.'), 403
    data = request.get_json(silent=True) or {}
    row={'user_id':user['id']}
    for front, back in PROFILE_FIELDS.items():
        val=data.get(front)
        if front in ('age','experience'):
            try: val=int(val) if val not in (None,'') else None
            except (ValueError,TypeError): val=None
        row[back]=val if val != '' else None
    row['username'] = str(row.get('username') or user.get('username') or '').lstrip('@')
    try:
        resp=requests.post(f'{SUPABASE_URL}/rest/v1/profiles?on_conflict=user_id',headers=sb_headers(token,'resolution=merge-duplicates,return=representation'),json=row,timeout=20)
    except requests.RequestException as e: return jsonify(error=f'Could not reach Supabase: {e}'), 502
    if not resp.ok: return jsonify(error=sb_error(resp)), resp.status_code
    return jsonify(ok=True, profile=(resp.json()[0] if resp.content and isinstance(resp.json(), list) and resp.json() else None)), 200

@app.delete('/api/profiles/<profile_id>')
def delete_profile(profile_id):
    err = require_config()
    if err: return err
    auth, failure = require_user()
    if failure: return failure
    token, user = auth
    try: resp=requests.delete(f'{SUPABASE_URL}/rest/v1/profiles?id=eq.{profile_id}',headers=sb_headers(token,'return=minimal'),timeout=20)
    except requests.RequestException as e: return jsonify(error=f'Could not reach Supabase: {e}'), 502
    if not resp.ok: return jsonify(error=sb_error(resp)), resp.status_code
    return jsonify(ok=True)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT',5000)))
