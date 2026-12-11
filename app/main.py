"""
Insurance claim form filler (web app + API). One deployment serves one client, whose rules come from the
ontology file selected by CLIENT_ONTOLOGY. Same code runs locally and on Railway.

Flow: Google sign-in -> branch -> insurer for that branch -> upload customer PDF -> intake details -> submit
      -> (review flagged items, only if any) -> download <Insurer>_<CUSTOMER_NAME>_<DP|TVM>.pdf

Run locally:   .\\run_local.ps1            (reads .env)
Railway:       Procfile -> uvicorn app.main:app --host 0.0.0.0 --port $PORT
"""
from __future__ import annotations

import datetime as dt
import json
import os
import secrets
import threading
import time
import traceback
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.middleware.sessions import SessionMiddleware

REPO = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"


def _load_env_file():
    env = REPO / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env_file()

from kvp_pipeline import ontology as onto  # noqa: E402  (after .env so LOGS_DIR etc. apply)
from kvp_pipeline import form_render as fr  # noqa: E402
from kvp_pipeline.mapping import load_definition, replan_with_edits  # noqa: E402
from kvp_pipeline.run import _write, extract_upload, fill_and_save, resolve_and_map  # noqa: E402

ON_RAILWAY = bool(os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("RAILWAY_PROJECT_ID"))
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
ALLOWED_EMAILS = [e.strip().lower() for e in os.environ.get("ALLOWED_EMAILS", "").split(",") if e.strip()]
DEFAULT_USER_NAME = os.environ.get("DEFAULT_USER_NAME", "User")      # per deployment, e.g. Rupak
LOGIN_USERNAME = os.environ.get("LOGIN_USERNAME", "").strip()
LOGIN_PASSWORD = os.environ.get("LOGIN_PASSWORD", "").strip()
PASSWORD_LOGIN = bool(LOGIN_USERNAME and LOGIN_PASSWORD)
LOCKOUT_FAILS, LOCKOUT_S = 5, 15 * 60
FIXTURE = os.environ.get("KVP_FIXTURE") if not ON_RAILWAY else None      # dev only: replay a stored extraction
SIMULATE_CREDIT_EXHAUSTED = os.environ.get("SIMULATE_CREDIT_EXHAUSTED") == "1" and not ON_RAILWAY
MAX_UPLOAD_MB = 30


class CreditExhausted(Exception):
    """Anthropic refused to read a page because the API credit has run out."""
JOB_TTL_S = 3 * 3600

SESSION_SECRET = os.environ.get("SESSION_SECRET")
if not SESSION_SECRET:
    if ON_RAILWAY:
        raise RuntimeError("SESSION_SECRET must be set on Railway")
    SESSION_SECRET = secrets.token_hex(32)        # local: sessions reset on restart, which is fine

app = FastAPI(title="Insurance Claim Form Filler", docs_url=None, redoc_url=None)
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET, session_cookie="jsw_session",
                   max_age=12 * 3600, same_site="lax", https_only=ON_RAILWAY)

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


# ------------------------------------------------------------------ auth
def _user(request: Request) -> dict:
    u = request.session.get("user")
    if not u:
        raise HTTPException(401, "Please sign in")
    return u


def _sign_in(request: Request, email: str):
    request.session["user"] = {"email": email, "name": DEFAULT_USER_NAME, "at": int(time.time())}


@app.post("/api/auth/google")
async def auth_google(request: Request):
    from google.auth.transport import requests as grequests
    from google.oauth2 import id_token
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(500, "Google sign-in is not configured (GOOGLE_CLIENT_ID)")
    body = await request.json()
    try:
        info = id_token.verify_oauth2_token(body.get("credential", ""), grequests.Request(), GOOGLE_CLIENT_ID)
    except ValueError:
        raise HTTPException(401, "Google sign-in could not be verified")
    email = (info.get("email") or "").lower()
    if not info.get("email_verified") or email not in ALLOWED_EMAILS:
        raise HTTPException(403, f"{email or 'This account'} is not allowed to use this app")
    _sign_in(request, email)
    return {"ok": True, "user": request.session["user"]}


_FAILS: dict[str, list] = {}      # client ip -> [failed attempts, locked until]


@app.post("/api/auth/password")
async def auth_password(request: Request):
    """Simple username/password sign-in for testing (credentials from LOGIN_USERNAME / LOGIN_PASSWORD)."""
    if not PASSWORD_LOGIN:
        raise HTTPException(404)
    ip = request.client.host if request.client else "?"
    fails, until = _FAILS.get(ip, [0, 0.0])
    if until > time.time():
        raise HTTPException(429, f"Too many wrong attempts. Try again in {-int(-(until - time.time()) // 60)} min.")
    body = await request.json()
    ok = secrets.compare_digest(str(body.get("username", "")).strip().lower(), LOGIN_USERNAME.lower()) & \
        secrets.compare_digest(str(body.get("password", "")), LOGIN_PASSWORD)
    if not ok:
        fails += 1
        _FAILS[ip] = [0, time.time() + LOCKOUT_S] if fails >= LOCKOUT_FAILS else [fails, 0.0]
        raise HTTPException(401, "Wrong user ID or password")
    _FAILS.pop(ip, None)
    _sign_in(request, LOGIN_USERNAME)
    return {"ok": True, "user": request.session["user"]}


@app.post("/api/auth/logout")
async def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/me")
async def me(request: Request):
    return {"user": request.session.get("user")}


# ------------------------------------------------------------------ config for the UI
def _field_char_limit(definition: dict, field: str, min_size: float) -> int | None:
    """Characters that fit the narrowest single-line spot printing this field (at the minimum font size).
    Spots marked shorten_to (small boxes that print only the part before the first comma) don't set the limit."""
    widths = [a["rect"][2] - a["rect"][0] for a in definition["anchors"]
              if a["kind"] == "text" and field in fr.paths_in(a.get("value")) and not a.get("shorten_to")]
    schema = definition.get("data_schema") or {}
    node, defs = schema, schema.get("$defs", {})
    for part in field.split("."):                     # the data model's own maxLength also caps the input
        node = (node.get("properties") or {}).get(part) or {}
        ref = node.get("$ref") or next((x["$ref"] for x in node.get("anyOf", []) if "$ref" in x), None)
        if ref:
            node = defs.get(ref.split("/")[-1], {})
    model_max = node.get("maxLength") or next((x.get("maxLength") for x in node.get("anyOf", []) if x.get("maxLength")), None)
    if not widths:
        return model_max
    fit = int(min(widths) // fr.text_width("N", min_size))
    return min(fit, model_max) if model_max else fit


@app.get("/api/config")
async def config():
    ont = onto.load()
    policy = ont["render_policy"]
    limits = {}
    for b in onto.branch_catalog(ont):
        for i in b["insurers"]:
            _, _, definition, _ = load_definition(i["form_id"])
            limits[i["form_id"]] = {"accident_place": _field_char_limit(definition, "accident.place", policy["min_font_size"])}
    return {
        "google_client_id": GOOGLE_CLIENT_ID or None,
        "password_login": PASSWORD_LOGIN,
        "client": {"name": ont["entities"]["business"]["name"]},
        "dev_fixture": bool(FIXTURE),
        "branches": onto.branch_catalog(ont),
        "accident_types": [{"id": k, "label": {"stone_hit": "Stone hit", "tree_branch_moving": "Tree branch",
                                               "tree_branch_parked": "Tree branch", "other": "Other"}.get(k, k),
                            "state": v["vehicle_state"], "description": v["description"], "manual": bool(v.get("manual"))}
                           for k, v in ont["accident_types"].items()],
        "accident_description_max": next((q.get("max_length") for q in ont["intake"]["questions"]
                                          if q["id"] == "accident_description"), 300),
        "field_limits": limits,
        "output_example": ont["output"]["example"],
    }


# ------------------------------------------------------------------ claims
def _cleanup_jobs():
    now = time.time()
    with JOBS_LOCK:
        for k in [k for k, j in JOBS.items() if now - j["created"] > JOB_TTL_S]:
            JOBS.pop(k, None)


def _schema_for(definition: dict, path: str) -> dict:
    node = definition["data_schema"]
    for part in path.split("."):
        props = node.get("properties", {})
        node = props.get(part, {})
        if "$ref" in node:
            node = definition["data_schema"]["$defs"][node["$ref"].split("/")[-1]]
    return node


def _plain(reason: str) -> str:
    """Pipeline reasons -> wording for the person checking the form."""
    r = reason.lower()
    if r.startswith("low confidence"):
        return "Hard to read on the scan - please check against the original card."
    if "disagree" in r:
        return "The documents don't agree on this value - please check."
    if "differ slightly" in r:
        return "Spelling differs slightly between documents - please check."
    if "failed validation" in r:
        return "This doesn't look like a valid value - please check."
    if "does not fit" in r:
        return "Too long for the printed space on the form - please shorten."
    if "instructed source" in r:
        return "The usual document for this wasn't in the upload - taken from another document."
    return reason


def _review_items(log: dict, definition: dict) -> list[dict]:
    items = []
    for e in log["fields"]:
        if e["status"] not in ("needs_review", "print_overflow", "rejected"):
            continue
        label = next((r.get("label") for r in e["format_y"] if r.get("label")), e["field"])
        limit = None
        for r in e["format_y"]:
            rd = r.get("render") or {}
            if rd.get("fits") is False and r["kind"] == "text":
                a = next(x for x in definition["anchors"] if x["id"] == r["anchor"])
                limit = int((a["rect"][2] - a["rect"][0]) // fr.text_width("N", 6))
        sch = _schema_for(definition, e["field"])
        reasons = [n for n in e["notes"] if not n.startswith("from ")]
        for f in (e.get("from_facts") or {}).values():
            reasons += f.get("reasons") or []
        reasons = [_plain(r) for r in reasons]
        items.append({"field": e["field"], "label": label, "status": e["status"],
                      "value": e["value_in_form"] if e["value_in_form"] is not None else e.get("value"),
                      "input": "date" if sch.get("format") == "date" else "text",
                      "max_chars": limit, "reasons": list(dict.fromkeys(reasons))[:4]})
    return items


def _set_job(job_id: str, **kw):
    with JOBS_LOCK:
        JOBS[job_id].update(kw)


def _run_job(job_id: str, pdf: bytes, file_name: str, intake: dict, user: dict):
    try:
        ont = onto.load()
        _set_job(job_id, stage="extracting", message="Claude is reading the documents")
        fixture = Path(FIXTURE) if FIXTURE else None
        if SIMULATE_CREDIT_EXHAUSTED:          # local testing of the out-of-credit screen; never on Railway
            raise CreditExhausted()
        out_dir, kvp_log = extract_upload(pdf, file_name, ont, fixture)
        errs = kvp_log["extraction"]["page_errors"]
        if any(e.get("code") == "credit_exhausted" for e in errs):
            raise CreditExhausted()            # stop: never fill a form from a half-read document set
        if errs and len(errs) == kvp_log["upload"]["page_count"]:
            raise RuntimeError("Could not read any page: " + errs[0]["error"])
        _set_job(job_id, stage="mapping", message=f"Applying {ont['entities']['business']['name']} rules",
                 out_dir=str(out_dir))
        mapped = resolve_and_map(out_dir, kvp_log, ont, intake, None)
        if mapped["status"] != "mapped":
            raise RuntimeError(mapped["log"].get("reason", "Could not map the form"))
        _, _, definition, _ = load_definition(mapped["form_id"])
        review = _review_items(mapped["log"], definition)
        _set_job(job_id, mapped=mapped, definition_form_id=mapped["form_id"])
        if review:
            _set_job(job_id, stage="review", message="Please check these details", review=review)
            return
        _finish(job_id, ont, mapped, None, user)
    except CreditExhausted:
        msg = (onto.load().get("app", {}).get("messages", {}).get("credit_exhausted")
               or "Claude API credit has run out, so documents can't be read right now. Please recharge, then tap Try again.")
        print(f"[claim {job_id}] Claude API credit exhausted - claim stopped, user told to recharge")
        _set_job(job_id, stage="error", error_code="credit_exhausted", message=msg)
    except Exception as e:  # surfaced to the UI; full trace kept server-side
        traceback.print_exc()
        _set_job(job_id, stage="error", message=str(e) or e.__class__.__name__)


def _finish(job_id: str, ont: dict, mapped: dict, edits: dict | None, user: dict):
    _set_job(job_id, stage="filling", message="Filling the claim form")
    out_dir = Path(JOBS[job_id]["out_dir"])
    plan = None
    if edits:
        res = replan_with_edits(mapped["form_id"], mapped["log"]["form_data"], edits, ont)
        if res["rejected"]:
            bad = "; ".join(f"{k}: {v['error']}" for k, v in res["rejected"].items())
            _set_job(job_id, stage="review", message=f"Please correct: {bad}")
            return
        mapped["log"]["form_data"] = res["form_data"]
        plan = res["render_plan"]
    out = fill_and_save(out_dir, ont, mapped, plan)
    log_path = out_dir / "template_mapping.json"
    log = json.loads(log_path.read_text(encoding="utf-8"))
    log["review"] = {"edits": edits or {}, "by": user["email"], "at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
    log["final_form_data"] = mapped["log"]["form_data"]
    log["output"] = {"file_name": out["file_name"], "print_warnings": out["warnings"]}
    _write(log_path, log)
    _set_job(job_id, stage="ready", message="Form filled", file_name=out["file_name"], pdf_path=str(out["path"]),
             warnings=out["warnings"])


@app.post("/api/claims")
async def create_claim(request: Request, file: UploadFile = File(...), branch: str = Form(""), insurer: str = Form(""),
                       claim_mode: str = Form(""), accident_date: str = Form(""), accident_time: str = Form(""),
                       accident_place: str = Form(""), accident_type: str = Form(""), estimate_amount: str = Form(""),
                       accident_description: str = Form(""), vehicle_state: str = Form("")):
    user = _user(request)
    _cleanup_jobs()
    pdf = await file.read()
    if len(pdf) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"PDF is larger than {MAX_UPLOAD_MB} MB")
    if not pdf.startswith(b"%PDF"):
        raise HTTPException(400, "Please upload a PDF file")
    intake = {"branch": branch, "insurer": insurer, "claim_mode": claim_mode, "accident_date": accident_date,
              "accident_time": accident_time, "accident_place": accident_place, "accident_type": accident_type,
              "estimate_amount": estimate_amount,
              "accident_description": accident_description, "vehicle_state": vehicle_state}
    ont = onto.load()
    parsed = onto.parse_intake(ont, intake)
    if parsed["questions_to_ask"]:
        return JSONResponse({"error": "missing_details", "questions": parsed["questions_to_ask"]}, status_code=422)
    job_id = uuid.uuid4().hex
    with JOBS_LOCK:
        JOBS[job_id] = {"id": job_id, "created": time.time(), "user": user["email"], "stage": "queued",
                        "message": "Starting"}
    threading.Thread(target=_run_job, args=(job_id, pdf, file.filename or "upload.pdf", intake, user), daemon=True).start()
    return {"job_id": job_id}


def _job(request: Request, job_id: str) -> dict:
    user = _user(request)
    j = JOBS.get(job_id)
    if not j or j["user"] != user["email"]:
        raise HTTPException(404, "Claim not found or expired")
    return j


@app.get("/api/claims/{job_id}")
async def claim_status(request: Request, job_id: str):
    j = _job(request, job_id)
    return {k: j.get(k) for k in ("stage", "message", "review", "file_name", "warnings", "error_code")}


@app.post("/api/claims/{job_id}/finalize")
async def finalize(request: Request, job_id: str):
    user = _user(request)
    j = _job(request, job_id)
    if j.get("stage") != "review":
        raise HTTPException(409, "Nothing to review")
    body = await request.json()
    edits = {k: v for k, v in (body.get("edits") or {}).items() if k in {i["field"] for i in j["review"]}}
    threading.Thread(target=lambda: _safe_finish(job_id, j, edits, user), daemon=True).start()
    return {"ok": True}


def _safe_finish(job_id, j, edits, user):
    try:
        _finish(job_id, onto.load(), j["mapped"], edits, user)
    except Exception as e:
        traceback.print_exc()
        _set_job(job_id, stage="error", message=str(e))


@app.get("/api/claims/{job_id}/pdf")
async def download(request: Request, job_id: str):
    j = _job(request, job_id)
    if j.get("stage") != "ready":
        raise HTTPException(409, "Form not ready")
    name = j["file_name"]
    return FileResponse(j["pdf_path"], media_type="application/pdf", filename=name,
                        headers={"Content-Disposition": f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}",
                                 "Cache-Control": "no-store"})


# ------------------------------------------------------------------ UI
@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/healthz")
async def health():
    return Response("ok")
