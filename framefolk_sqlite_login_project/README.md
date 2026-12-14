# Framefolk — SQLite login starter

## What this adds
- Real creator and employer account registration and sign-in.
- SQLite database file (`framefolk.db`) created automatically.
- Passwords stored as salted Werkzeug password hashes, never plaintext.
- Session-based sign-in that survives page refreshes.
- Unique usernames and email addresses.

## Run locally
1. Install Python 3.10+.
2. Open a terminal in this folder.
3. Create and activate a virtual environment (optional but recommended):
   - Windows: `py -m venv .venv` then `.venv\\Scripts\\activate`
   - macOS/Linux: `python3 -m venv .venv` then `source .venv/bin/activate`
4. Install dependencies: `pip install -r requirements.txt`
5. Start: `python app.py`
6. Open http://127.0.0.1:5000

The database is stored in `framefolk.db` in this folder. Back it up regularly.

## Important limitations / production checklist
- This version persists login accounts only. Creator profile data still uses browser localStorage; it is not yet shared between devices or accounts.
- Employer registration is open in this starter. Before public launch, restrict employer accounts or add an approval workflow.
- Set a long random `FRAMEFOLK_SECRET_KEY` environment variable before deployment.
- Use HTTPS, secure cookie settings, CSRF protection, rate limiting, email verification and password reset before production.
- SQLite is suitable for local development or a small single-instance app. For a public multi-user deployment, use managed PostgreSQL and a hosted backend.
