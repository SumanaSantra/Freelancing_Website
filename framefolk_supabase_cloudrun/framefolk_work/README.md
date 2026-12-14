# Framefolk — Supabase-connected Flask app

This version replaces browser `localStorage` profile storage and the local SQLite login database with **Supabase Auth + Supabase PostgreSQL**. The Flask app runs on Google Cloud Run.

## What this version does

- Creator and employer accounts register/sign in through Supabase Auth.
- Creator profiles are saved in the shared Supabase `profiles` table.
- Signed-in users (creators and employers) can browse the same directory from different browsers/devices.
- A creator can create or update only the profile associated with their own Supabase account.
- Employer accounts can browse profiles but cannot create/edit creator profiles.
- Passwords are handled by Supabase Auth; this app does not store passwords itself.

## Step 1 — Create the database table and security policies

1. Open your Supabase project.
2. Open **SQL Editor** → **New query**.
3. Open `supabase_setup.sql` from this project, copy the complete contents, paste it into the SQL Editor, and click **Run**.
4. In **Table Editor**, confirm that the `profiles` table exists.

The SQL enables Row Level Security (RLS). Only authenticated users can read the directory. Each creator can insert/update/delete only their own row. Profile contact details are visible to all signed-in users, so tell creators this before they submit.

## Step 2 — Set Cloud Run environment variables

In Google Cloud Console → Cloud Run → `framefolk` → **Edit and deploy new revision** → **Containers** → **Variables & Secrets**, add:

- `SUPABASE_URL` = Supabase Project URL
- `SUPABASE_KEY` = Supabase Publishable key (or legacy anon key; never use the service-role/secret key)
- `FRAMEFOLK_SECRET_KEY` = a long random secret string used to sign Flask sessions

Save and deploy the revision. Do not paste credentials into source code or commit them to GitHub. Prefer Secret Manager for long-lived production credentials.

## Step 3 — Deploy this project to Cloud Run

The project root must contain `app.py`, `requirements.txt`, `Procfile`, `supabase_setup.sql`, `README.md`, and the `templates/` folder. From Cloud Shell, in that folder:

```bash
gcloud run deploy framefolk --source . --region asia-south1 --allow-unauthenticated --max-instances 2
```

The web page itself is public, but profile APIs require sign-in. If you deploy from a GitHub repository, commit and push all files in this package first, then deploy from the updated source folder.

## Step 4 — Test

1. Open the Cloud Run service URL.
2. Create a Creator account with an email, password (8+ characters), and public username.
3. If Supabase email confirmation is enabled, click the confirmation link sent to your email, then sign in.
4. Add a creator profile.
5. Open the same URL in another browser/device, create/sign in to a different account, and confirm the profile appears in the directory.
6. Sign in as an Employer to verify it can browse profiles but cannot edit creator records.

## Important notes

- This package uses Supabase Auth REST endpoints and Supabase PostgREST from Flask. It requires outbound HTTPS access from Cloud Run.
- Do not set `SUPABASE_KEY` to a service-role/secret key. The app uses the signed-in user's access token so RLS remains enforced.
- This is a functional starter, not a complete hardened production marketplace. Before a public launch, add rate limiting, CSRF protection, password reset UX, employer verification/approval, privacy controls for phone/email, audit logging, and backups.
- Anyone with a signed-in account can see profile contact details under the included policy. Adjust the UI and database policies if contact details should be employer-only or hidden until a booking enquiry.
- The app does not upload photos/videos; it stores URLs supplied by creators. For actual file uploads, configure Supabase Storage and bucket policies separately.
- Cloud Run may require a billing account. Free usage is limited by current Google Cloud and Supabase quotas; exceeding them can incur charges.
