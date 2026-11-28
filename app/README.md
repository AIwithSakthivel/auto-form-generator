# Web app

Flow: **sign in → branch → insurer for that branch → upload the customer's combined PDF → claim details →
Generate → (confirm flagged items, only if any) → download `<Insurer>_<CUSTOMER_NAME>_<BRANCHCODE>.pdf`**

One FastAPI service (`app/main.py`) serves both the phone-first UI (`app/static/index.html`) and the API.

## Settings (environment variables)

Locally they live in a `.env` file in the project root (never committed). On Railway, set them under **Variables**.

| Variable | Required | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | yes | Claude API key (Console → API Keys) |
| `ANTHROPIC_WORKSPACE_ID` | if the key is organisation-wide | `wrkspc_...` - needed when the API says the key "is not scoped to a workspace" |
| `LOGIN_USERNAME`, `LOGIN_PASSWORD` | yes | sign-in. 5 wrong attempts lock that device out for 15 minutes |
| `SESSION_SECRET` | on Railway | long random string (`python -c "import secrets;print(secrets.token_hex(32))"`) |
| `DEFAULT_USER_NAME` | no | name shown after sign-in (default `User`) |
| `CLIENT_ONTOLOGY` | no | the client's rules file (default `ontology/jswindshields.ontology.json`) |
| `LOGS_DIR` | on Railway | folder on a mounted volume for logs and filled PDFs (e.g. `/data`) |
| `GOOGLE_CLIENT_ID`, `ALLOWED_EMAILS` | no | Google sign-in - parked for later; leave empty |
| `KVP_FIXTURE` | local only | replay a stored extraction instead of calling Claude (ignored on Railway) |
| `SIMULATE_CREDIT_EXHAUSTED` | local only | `1` = every claim behaves as if the Claude credit has run out, to preview that screen (ignored on Railway) |

When Anthropic refuses a page for lack of credit (HTTP 402 or "credit balance is too low"), the claim stops - no
partial form is produced - and the user sees the client's `app.messages.credit_exhausted` text from the ontology with
a **Try again** button that re-sends the same claim.

## Run on this PC

```powershell
.\run_local.ps1          # http://localhost:8000 (this laptop only)
.\run_local.ps1 -Lan     # also reachable from devices on the same Wi-Fi; prints the address
```

`-Lan` needs a one-time Windows setup: Wi-Fi network profile **Private**, and (as Administrator)
`New-NetFirewallRule -DisplayName "Claim app (8000)" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private`.

Phone-sized preview on the laptop: open the app, **F12**, then **Ctrl+Shift+M** and pick a device.

## Deploy to Railway

1. Push this repository to GitHub (see the root README - keep the repository **private**).
2. Railway → New Project → **Deploy from GitHub repo**. Railway detects Python from `requirements.txt` and
   `.python-version` and starts the app with the `Procfile`.
3. Add the variables above (`ANTHROPIC_API_KEY`, `ANTHROPIC_WORKSPACE_ID`, `LOGIN_USERNAME`, `LOGIN_PASSWORD`,
   `SESSION_SECRET`, `DEFAULT_USER_NAME`). Use a strong password - the app is on the public internet and every
   claim spends Claude credit.
4. Add a **Volume** mounted at `/data` and set `LOGS_DIR=/data` so logs and filled PDFs survive redeploys.
5. Settings → Networking → **Generate Domain**. Open it, sign in, run one claim end to end.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/config` | client name, branches + insurers, accident types, field limits |
| POST | `/api/auth/password` | user ID + password sign-in |
| POST | `/api/claims` | multipart: PDF + details → `job_id` |
| GET | `/api/claims/{id}` | stage: `extracting` → `mapping` → `review` / `filling` → `ready` / `error` |
| POST | `/api/claims/{id}/finalize` | confirmed/edited review values → fill |
| GET | `/api/claims/{id}/pdf` | download the filled PDF |
| GET | `/healthz` | liveness check |

Every claim writes `kvp_extraction.json`, `template_mapping.json` and the filled PDF to `<LOGS_DIR>/uploads/<upload_id>/`.
