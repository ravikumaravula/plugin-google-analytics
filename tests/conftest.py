"""
Test setup: the plugin's real routes inside NousViz core's real route
registration and auth middleware. The database, sessions and Google are faked.

Run with core's Python, from this repository:

    ../nousviz-app/.venv/bin/python -m pytest tests

Core is read from the `main` branch of ../nousviz-app, whatever branch is
checked out there. NOUSVIZ_CORE / NOUSVIZ_CORE_REF name another checkout / ref.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
SLUG = "google-analytics"
CORE = Path(os.environ.get("NOUSVIZ_CORE", ROOT.parent / "nousviz-app"))
CORE_REF = os.environ.get("NOUSVIZ_CORE_REF", "main")


class FakeDb:
    """Answers the few queries the routes make. `error` makes every one fail."""

    def __init__(self) -> None:
        self.error: Exception | None = None
        self.sql: list[str] = []

    @contextlib.contextmanager
    def connect(self, *_a, **_k):
        yield self

    def cursor(self, *_a, **_k):
        return self

    def execute(self, sql, _params=None):
        self.sql.append(sql)
        if self.error:
            raise self.error

    def fetchone(self):
        return (False,) if "EXISTS" in self.sql[-1] else (1,)

    def fetchall(self):
        return []

    def commit(self):
        pass

    rollback = commit


@pytest.fixture(scope="session")
def core(tmp_path_factory):
    """Core's modules, imported from an export of CORE_REF."""
    if not (CORE / ".git").exists():
        pytest.skip(f"no nousviz-app checkout at {CORE}")
    target = tmp_path_factory.mktemp("core")
    tar = subprocess.run(["git", "-C", str(CORE), "archive", CORE_REF, "apps/api", "sdk"],
                         check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as archive:
        archive.extractall(target, filter="data")
    sys.path[:0] = [str(target / "apps" / "api"), str(target / "sdk"), str(ROOT / "src")]
    os.environ["AUTH_REQUIRED"] = "true"

    import nousviz_sdk
    import src.db
    import src.middleware.auth
    import src.plugin_loader
    import src.plugin_validation
    import src.rbac.plugin_visibility
    import src.rbac.routes
    import src.routes.auth
    assert Path(src.db.__file__).is_relative_to(target) and Path(nousviz_sdk.__file__).is_relative_to(target)
    return SimpleNamespace(db=src.db, middleware=src.middleware.auth, loader=src.plugin_loader, sdk=nousviz_sdk,
                           rbac=src.rbac.routes, auth=src.routes.auth, validation=src.plugin_validation,
                           visibility=src.rbac.plugin_visibility)


@pytest.fixture(params=["included router", "flat routes"])
def nousviz(core, monkeypatch, request):
    """NousViz with this plugin loaded. FastAPI versions differ in whether
    app.routes lists an included router's routes, so both forms are tested."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    db = FakeDb()
    monkeypatch.setattr(core.sdk, "get_pg_conn", db.connect)
    monkeypatch.setattr(core.sdk, "get_credential", lambda *a, **k: "stub")
    monkeypatch.setattr(core.sdk, "start_oauth_flow", lambda **k: "stub-state")
    monkeypatch.setattr(core.sdk.settings, "get_connection_field", lambda *a, **k: "stub")

    import google_analytics_client as google
    monkeypatch.setattr(google, "refresh_access_token", lambda **k: {"access_token": "stub"})
    monkeypatch.setattr(google.AdminClient, "list_account_summaries", lambda self: [])

    spec = importlib.util.spec_from_file_location("ga_routes_under_test", ROOT / "api" / "routes.py")
    routes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(routes)

    # Start from an empty permission registry each time.
    monkeypatch.setattr(core.loader, "_load_plugin_manifests",
                        lambda: {SLUG: yaml.safe_load((ROOT / "plugin.yaml").read_text())})
    core.rbac.ROUTE_PERMISSIONS.clear()
    core.rbac.PLUGIN_ROUTE_GUARDS.clear()
    core.rbac._GUARD_PATTERNS.clear()

    app = FastAPI()
    if request.param == "flat routes":
        for r in routes.router.routes:
            app.add_api_route("/api" + r.path, r.endpoint, methods=list(r.methods))
    else:
        app.include_router(routes.router, prefix="/api")
    core.loader._auto_register_plugin_routes(app)
    app.add_middleware(core.middleware.AuthMiddleware)

    # Who is calling: role None = signed out.
    caller = SimpleNamespace(role=None, api_key=False, password_confirmed=True)

    def identity(_request):
        if caller.api_key:
            return "apikey:test"
        return f"session:{caller.role}@test" if caller.role else None

    def stash(req, _identity):
        req.state.real_user_id = "00000000-0000-0000-0000-000000000000"

    monkeypatch.setattr(core.middleware, "get_authenticated_identity", identity)
    monkeypatch.setattr(core.middleware, "_stash_session_metadata", stash)
    monkeypatch.setattr(core.middleware, "_update_last_seen", lambda r: None)
    monkeypatch.setattr(core.auth, "get_me", lambda r, _=None: {"id": "u", "role": caller.role, "email": "t@test"})

    # No per-user plugin allowlist (newer cores look one up on every plugin route).
    monkeypatch.setattr(core.visibility, "get_pg_conn", FakeDb().connect)

    # Core's own requires_step_up runs; only its session row is faked.
    @contextlib.contextmanager
    def session_db():
        yield None

    def session_cursor(_conn):
        minutes = 5 if caller.password_confirmed else -5
        row = {"step_up_until": datetime.now(timezone.utc) + timedelta(minutes=minutes)}
        return SimpleNamespace(execute=lambda *a: None, fetchone=lambda: row)

    monkeypatch.setattr(core.db, "get_pg_conn", session_db)
    monkeypatch.setattr(core.db, "dict_cursor", session_cursor)

    client = TestClient(app, raise_server_exceptions=False, headers={"X-Session-Token": "test"})

    def call(method, path):
        return client.request(method, f"/api/plugins/{SLUG}{path}")

    return SimpleNamespace(call=call, caller=caller, db=db, google=google, router=routes.router)
