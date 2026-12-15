"""Open the whole system on this computer with fictional data.

    python scripts/preview_workspace.py --build     first run, or after frontend changes
    python scripts/preview_workspace.py             open it again
    python scripts/preview_workspace.py --reset     rebuild the data for today

It ignores every .env file, keeps its own SQLite database under backend/devdata,
and serves a frontend built to talk only to itself. It cannot reach the company
database, the live API, email or SMS.
"""
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist-preview"
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
# Values given here win over frontend/.env, which names the live API.
BUILD = {"VITE_API_BASE_URL": "/", "VITE_DISABLE_AUTH": "false", "VITE_ENABLE_AUTH_BOOTSTRAP": "false", "VITE_ASSISTANT_REMOTE": "false"}
API = ("/api/", "/auth/", "/ai/", "/health", "/metrics", "/docs", "/openapi.json")


def build_frontend():
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("Install Node.js to build the frontend")
    subprocess.run([npm, "run", "build", "--", "--outDir", DIST.name, "--emptyOutDir"], cwd=FRONTEND, env={**os.environ, **BUILD}, check=True)


def check_build():
    """Refuse a build that would send preview sign-ins to the live API."""
    if not (DIST / "index.html").is_file():
        raise SystemExit("Build the preview first: python scripts/preview_workspace.py --build")
    live = {"onrender.com"}
    for name in (".env", ".env.local", ".env.production"):
        file = FRONTEND / name
        if file.is_file():
            for line in file.read_text(encoding="utf-8").splitlines():
                key, _, value = line.partition("=")
                if key.strip() == "VITE_API_BASE_URL" and value.strip():
                    live.add(value.strip().strip("\"'").rstrip("/"))
    for script in (DIST / "assets").glob("*.js"):
        content = script.read_text(encoding="utf-8", errors="ignore")
        if any(address in content for address in live):
            raise SystemExit("This build points at the live API. Run again with --build.")


def check_port(port):
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(f"Port {port} is already in use. Close the other preview, or add --port {port + 1}")


def isolate(folder, company=False):
    """Load the API with fixed settings, before anything reads the real ones."""
    import app.config as config
    off = dict.fromkeys(["smtp_host", "smtp_username", "smtp_password", "smtp_from_email", "twilio_account_sid", "twilio_auth_token", "twilio_from_number", "whatsapp_account_sid",
                         "whatsapp_auth_token", "whatsapp_from_number", "seed_admin_email", "seed_admin_password", "developer_email", "developer_purge_token", "openai_api_key"])
    config.settings = config.Settings(_env_file=None, **off, database_url="sqlite:///" + (folder / "preview.db").as_posix(), jwt_secret="preview-only-" + "0" * 32, auto_create_tables=True,
                                      preview_mode=True, preview_profile="company" if company else "workflow", disable_auth=False, enable_auth_bootstrap=False, whatsapp_enabled=False, oidc_enabled=False, multi_tenant_enabled=False, assistant_tools_enabled=False,
                                      enforce_https=False, cors_origins="", outbox_worker_batch_size=0)
    for name in ("ERP_DOCUMENT_STORAGE", "RENDER"):
        os.environ.pop(name, None)
    os.environ["ERP_DOCUMENT_DIR"] = str(folder / "uploads")
    os.environ["BACKUP_DIR"] = str(folder / "backups")
    from app.main import app
    from app.db import SessionLocal, engine
    if engine.url.get_backend_name() != "sqlite" or Path(engine.url.database).parent != folder:
        raise SystemExit("The preview did not get its own database, so it stopped")
    return app, SessionLocal


def app_client(app):
    from fastapi.testclient import TestClient
    return TestClient(app)


def fill(app, session, inventory=None, technicians=None):
    if inventory and technicians:
        from seed_company_review import build, fingerprint
        import json
        folder = Path(session.kw["bind"].url.database).parent
        manifest = folder / "seed-manifest.json"
        expected = fingerprint(inventory, technicians)
        if manifest.exists():
            saved = json.loads(manifest.read_text(encoding="utf-8"))
            if all(saved.get(k) == v for k, v in expected.items()): return
            raise SystemExit("Source workbooks changed. Use a fresh --folder to keep the previous review intact.")
        print("Importing company workbooks into the isolated review database", flush=True)
        report = build(app_client(app), session, inventory, technicians)
        manifest.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("Company sources imported; private reconciliation is in seed-manifest.json", flush=True)
        return
    from app.erp_models import Contract
    with session() as db:
        if db.query(Contract.id).first():
            return
    try:
        from fastapi.testclient import TestClient
    except (ImportError, RuntimeError):
        raise SystemExit("Install the test tools first: pip install -r backend/requirements-dev.txt")
    import preview_data
    print("Entering fictional data as each role. This takes about a minute.", flush=True)
    started = time.perf_counter()
    preview_data.build(TestClient(app), session)
    print(f"Ready in {time.perf_counter() - started:.0f} seconds", flush=True)


def site(api):
    """One address for the app and its API. The live system has one for each."""
    from starlette.responses import FileResponse
    root = DIST.resolve()

    async def serve(scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or scope["method"] not in {"GET", "HEAD"} or path.startswith(API):
            return await api(scope, receive, send)
        target = (root / path.lstrip("/")).resolve()
        if target.is_file() and target.is_relative_to(root):
            cache = "public, max-age=31536000, immutable" if target.parent.name == "assets" else "no-cache"
            return await FileResponse(target, headers={"Cache-Control": cache})(scope, receive, send)
        # /users and /customers are both pages and API paths; only a page visit asks for HTML.
        if "text/html" in dict(scope["headers"]).get(b"accept", b"").decode("latin-1"):
            return await FileResponse(root / "index.html", headers={"Cache-Control": "no-store"})(scope, receive, send)
        return await api(scope, receive, send)

    return serve


def main():
    parser = argparse.ArgumentParser(description="Open the system on this computer with fictional data")
    parser.add_argument("--port", type=int, default=8020)
    parser.add_argument("--build", action="store_true", help="build the frontend first")
    parser.add_argument("--reset", action="store_true", help="delete the preview data and enter it again for today")
    parser.add_argument("--inventory", help="Private inventory workbook for a source-backed company review")
    parser.add_argument("--technicians", help="Private technician zoning workbook")
    parser.add_argument("--users", help="Private approved login roster CSV; company review only")
    parser.add_argument("--folder", default=None, help="folder name under backend/devdata")
    args = parser.parse_args()
    if bool(args.inventory) != bool(args.technicians):
        raise SystemExit("Supply both --inventory and --technicians for a company review")
    if args.users and not args.inventory:
        raise SystemExit("--users requires a source-backed company review")
    if args.users and not Path(args.users).is_file():
        raise SystemExit("The private approved login roster was not found")
    for source in (args.inventory, args.technicians):
        if source and not Path(source).is_file(): raise SystemExit("A source workbook was not found")
    folder = (ROOT / "backend" / "devdata" / (args.folder or ("company-review" if args.inventory else "workspace-preview"))).resolve()
    if folder.parent != ROOT / "backend" / "devdata":
        raise SystemExit("Choose a folder name, not a path")
    if args.build:
        build_frontend()
    check_build()
    check_port(args.port)
    if args.reset and folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)
    app, session = isolate(folder, company=bool(args.inventory))
    from app.db import engine, ensure_schema
    ensure_schema(engine)
    try:
        fill(app, session, args.inventory, args.technicians)
    except BaseException:
        # Rejected source files must never remove an existing private review.
        # Inspect a failed new import or choose a fresh folder before retrying.
        engine.dispose()
        raise
    roster = Path(args.users) if args.users else ROOT / "backend/devdata/company-accounts/Western_Pumps_User_Logins.csv"
    if args.inventory and roster.is_file():
        from company_users import apply_company_users
        result = apply_company_users(session, roster, os.environ.get("COMPANY_USER_INITIAL_PASSWORD"))
        print(f"Approved company roster applied: {result}", flush=True)
    import preview_data
    import uvicorn
    print(f"\nOpen http://localhost:{args.port} and sign in. Review-account password: {preview_data.PASSWORD}\n")
    if args.inventory and roster.is_file():
        print("Company accounts use their provisioned passwords, with first-login changes preserved.")
    from sqlalchemy import select
    from app.models import User
    for key, (name, role, *_) in preview_data.PEOPLE.items():
        with session() as db:
            user = db.scalar(select(User).where(User.email == preview_data.EMAIL.format(key), User.is_active.is_(True)))
            if user is None:
                continue
        label = f"Review {role.replace('_', ' ')}" if args.inventory else name
        print(f"  {preview_data.EMAIL.format(key):26} {label:18} {role.replace('_', ' ')}")
    print("\nPress Ctrl+C to stop.", flush=True)
    uvicorn.run(site(app), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
